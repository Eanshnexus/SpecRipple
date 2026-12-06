import React, { useEffect, useState } from "react";
import {
  Activity,
  BarChart3,
  CalendarClock,
  CheckCircle2,
  FileCheck2,
  GitCompareArrows,
  Layers,
  Network,
  ShieldAlert,
  Sliders,
  Upload,
} from "lucide-react";
import {
  fetchHealth,
  fetchProjectDetails,
  fetchProjects,
  runAnalyzeProject,
} from "./api";
import { EvidenceDrawer } from "./components/EvidenceDrawer";
import { CounterfactualSimulatorView, RecoveryIntelligenceView } from "./components/RecoveryAndSimulatorView";
import { RippleGraphView } from "./components/RippleGraphView";
import { ScheduleGanttView } from "./components/ScheduleGanttView";
import {
  AgentConsoleView,
  BenchmarkLabView,
  ByodUploadView,
  EvidenceVaultView,
  HumanReviewView,
} from "./components/VaultReviewAndConsoleViews";
import type {
  EvidenceItem,
  EvidenceValidationResult,
  HumanReviewItem,
  JobRecord,
  ProjectBundleData,
  ProjectSummary,
} from "./types";

type TabId =
  | "overview"
  | "revisions"
  | "ripple"
  | "recovery"
  | "schedule"
  | "simulator"
  | "vault"
  | "review"
  | "console"
  | "benchmarks"
  | "upload";

interface NavGroup {
  group: string;
  items: Array<{ id: TabId; label: string; icon: React.ReactNode }>;
}

const NAV_GROUPS: NavGroup[] = [
  {
    group: "Assessment",
    items: [
      { id: "overview", label: "Project Overview", icon: <Layers size={15} /> },
      { id: "revisions", label: "Revision Intelligence", icon: <GitCompareArrows size={15} /> },
      { id: "ripple", label: "Ripple Graph", icon: <Network size={15} /> },
    ],
  },
  {
    group: "Recovery & Controls",
    items: [
      { id: "recovery", label: "Recovery Intelligence", icon: <CheckCircle2 size={15} /> },
      { id: "schedule", label: "Schedule Intelligence", icon: <CalendarClock size={15} /> },
      { id: "simulator", label: "Counterfactual Sim", icon: <Sliders size={15} /> },
    ],
  },
  {
    group: "Assurance & Evidence",
    items: [
      { id: "vault", label: "Evidence Vault", icon: <FileCheck2 size={15} /> },
      { id: "review", label: "Human Review & RFIs", icon: <ShieldAlert size={15} /> },
    ],
  },
  {
    group: "Platform",
    items: [
      { id: "console", label: "Agent & MCP Console", icon: <Activity size={15} /> },
      { id: "benchmarks", label: "Benchmark Lab", icon: <BarChart3 size={15} /> },
      { id: "upload", label: "Bring Your Own Docs", icon: <Upload size={15} /> },
    ],
  },
];

function SpecRippleLogo() {
  return (
    <svg
      width="28"
      height="28"
      viewBox="0 0 28 28"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      aria-hidden="true"
    >
      <path d="M14 3.5L24.5 9L14 14.5L3.5 9L14 3.5Z" stroke="#D39262" strokeWidth="1.6" strokeLinejoin="round" />
      <path d="M24.5 14L14 19.5L3.5 14" stroke="#B87543" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
      <path d="M24.5 19L14 24.5L3.5 19" stroke="#8C552C" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
      <circle cx="14" cy="9" r="1.5" fill="#B87543" />
    </svg>
  );
}

function formatUsdShort(cents: number): string {
  const dollars = cents / 100;
  if (Math.abs(dollars) >= 1000) {
    const k = dollars / 1000;
    return `$${Number.isInteger(k) ? k : k.toFixed(1)}k`;
  }
  return `$${dollars.toLocaleString()}`;
}

function statusDotColor(state: string): string {
  if (state === "SATISFIED") return "var(--status-green)";
  if (state === "VIOLATED") return "var(--status-red)";
  return "var(--status-amber)";
}

export function App() {
  const [activeTab, setActiveTab] = useState<TabId>("overview");
  const [projects, setProjects] = useState<ProjectSummary[]>([]);
  const [selectedId, setSelectedId] = useState<string>("");
  const [bundle, setBundle] = useState<ProjectBundleData | null>(null);
  const [job, setJob] = useState<JobRecord | null>(null);
  const [reviews, setReviews] = useState<HumanReviewItem[]>([]);
  const [health, setHealth] = useState<{ offline_mode: boolean; mcp_server: string } | null>(null);
  const [loading, setLoading] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  const [revFilter, setRevFilter] = useState<string>("ALL");
  const [selectedReqId, setSelectedReqId] = useState<string | null>(null);

  const [drawer, setDrawer] = useState<{
    title: string;
    evidence: EvidenceItem[];
    validations?: EvidenceValidationResult[];
  } | null>(null);

  const loadProjectAndAnalyze = async (projectId: string, force = false) => {
    setLoading(true);
    setError(null);
    try {
      const details = await fetchProjectDetails(projectId);
      setBundle(details.bundle);
      setReviews(details.human_reviews);
      const completed = details.jobs.find((j) => j.status === "COMPLETED");
      if (completed && !force) {
        setJob(completed);
      } else {
        const ran = await runAnalyzeProject(projectId, force);
        setJob(ran);
      }
    } catch (err) {
      setError(String(err));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchHealth().then(setHealth).catch(() => { });
    fetchProjects()
      .then((list) => {
        setProjects(list);
        const preferred = list.find((p) => p.split === "samples") ?? list[0];
        if (preferred) {
          setSelectedId(preferred.project_id);
          loadProjectAndAnalyze(preferred.project_id);
        }
      })
      .catch((e) => setError(String(e)));
  }, []);

  const delta = job?.delta_result ?? null;
  const impact = job?.impact_result ?? null;
  const recovery = job?.recovery_result ?? null;

  const recPlan = recovery?.pareto_frontier.find((p) => p.is_recommended) ?? recovery?.pareto_frontier[0];
  const effectiveSelectedReqId =
    selectedReqId ??
    delta?.changes.find((c) => c.change_category === "MATERIAL")?.revised_requirement?.requirement_id ??
    delta?.changes[0]?.revised_requirement?.requirement_id ??
    null;
  const selectedChange = delta?.changes.find(
    (c) => (c.revised_requirement?.requirement_id ?? c.original_requirement?.requirement_id ?? null) === effectiveSelectedReqId
  );

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="sidebar-brand">
          <div className="brand-lockup">
            <SpecRippleLogo />
            <h1>SpecRipple</h1>
          </div>
          <p>Procurement Intelligence</p>
        </div>
        <nav className="nav-list" aria-label="Primary Navigation">
          {NAV_GROUPS.map((grp) => (
            <React.Fragment key={grp.group}>
              <div className="nav-group-label">{grp.group}</div>
              {grp.items.map((t) => (
                <button
                  key={t.id}
                  className={`nav-btn ${activeTab === t.id ? "active" : ""}`}
                  onClick={() => setActiveTab(t.id)}
                >
                  {t.icon}
                  <span>{t.label}</span>
                </button>
              ))}
            </React.Fragment>
          ))}
        </nav>
        <div className="sidebar-footer">
          <div>Mode: {health?.offline_mode ? "Offline Deterministic + NLP" : "Hybrid"}</div>
          <div className="mono" style={{ marginTop: 3, color: "#a9b5b0" }}>
            ECMR Engine · MCP Ready
          </div>
        </div>
      </aside>

      <div className="main-area">
        <header className="topbar">
          <div className="topbar-left">
            <div className="topbar-breadcrumb">
              <span>Projects</span>
              <span>/</span>
              <select
                aria-label="Active Project"
                className="select-input"
                value={selectedId}
                onChange={(e) => {
                  setSelectedId(e.target.value);
                  setSelectedReqId(null);
                  loadProjectAndAnalyze(e.target.value);
                }}
              >
                {projects.slice(0, 30).map((p) => (
                  <option key={p.project_id} value={p.project_id}>
                    {p.project_name} [{p.split}]
                  </option>
                ))}
              </select>
              {bundle && (
                <>
                  <span>/</span>
                  <span className="mono" style={{ color: "var(--deep-ink)", fontWeight: 600 }}>
                    {bundle.project_id}
                  </span>
                </>
              )}
            </div>
          </div>
          <div className="topbar-right">
            {bundle && (
              <>
                <a
                  className="btn"
                  href={`/api/projects/${encodeURIComponent(bundle.project_id)}/certificate.pdf`}
                  download
                >
                  Decision Certificate (PDF)
                </a>
                <a
                  className="btn"
                  href={`/api/projects/${encodeURIComponent(bundle.project_id)}/certificate.json`}
                  download
                >
                  JSON
                </a>
              </>
            )}
            <button
              className="btn btn-primary"
              disabled={loading}
              onClick={() => loadProjectAndAnalyze(selectedId, true)}
            >
              {loading ? "Running ECMR..." : "Re-Run Assessment"}
            </button>
          </div>
        </header>

        <main className="workspace">
          {error && (
            <div className="callout-banner" style={{ borderLeftColor: "var(--status-red)", background: "var(--status-red-bg)" }}>
              {error}
            </div>
          )}

          {activeTab === "overview" && bundle && job && delta && impact && recovery && (
            <>
              <div className="editorial-header">
                <div style={{ flex: "1 1 420px", minWidth: 0 }}>
                  <div className="editorial-eyebrow">
                    CHANGE ASSESSMENT · {bundle.project_id} · {bundle.synthetic ? "SYNTHETIC SCENARIO" : "USER UPLOADED PROJECT"}
                  </div>
                  <h2 className="editorial-title">{bundle.project_name}</h2>
                  <p className="editorial-sub">
                    {delta.summary.material ?? 0} material engineering revision(s) across {impact.evaluations.length} active
                    procurement commitment(s). Baseline completion Day{" "}
                    <span className="mono">{bundle.baseline_completion_day}</span> · Budget cap{" "}
                    <span className="mono">${(bundle.budget_cap_cents / 100).toLocaleString()}</span>.
                  </p>
                </div>
                <div style={{ display: "flex", gap: 8, alignItems: "center", flexShrink: 0 }}>
                  <button className="btn" onClick={() => setActiveTab("ripple")}>
                    Inspect Ripple Graph
                  </button>
                  <button className="btn btn-copper" onClick={() => setActiveTab("recovery")}>
                    View Recovery Plan
                  </button>
                </div>
              </div>

              <div className="decision-briefing">
                <div className="decision-kicker">
                  {(impact.summary.violated_commitments ?? 0) > 0 || (impact.summary.unresolved_commitments ?? 0) > 0
                    ? "DECISION REQUIRED"
                    : "PROCUREMENT ALIGNED"}
                </div>
                <div className="decision-headline">
                  {(impact.summary.violated_commitments ?? 0) > 0
                    ? `${impact.summary.violated_commitments} procurement order(s) require corrective action.`
                    : "No violated procurement orders detected under active evidence."}
                </div>
                <div className="decision-detail">
                  <strong>Operational Assessment Summary:</strong> Detected{" "}
                  <strong>{delta.summary.material ?? 0}</strong> material change(s) and filtered{" "}
                  <strong>{delta.summary.equivalent_rewrite ?? 0}</strong> equivalent rewrite(s).{" "}
                  <strong>{impact.summary.satisfied_commitments ?? 0}</strong> commitment(s) are safely preserved,{" "}
                  <strong>{impact.summary.violated_commitments ?? 0}</strong> violated commitment(s) require corrective
                  action, and <strong>{impact.summary.unresolved_commitments ?? 0}</strong> commitment(s) remain{" "}
                  <span className="mono">UNRESOLVED</span> pending {impact.rfi_drafts.length} targeted RFI(s).{" "}
                  {recovery.partial_recovery
                    ? "Recovery readiness is CONDITIONAL / PARTIAL until open RFIs are resolved."
                    : ""}
                </div>
              </div>

              <div className="metric-strip">
                <div className="metric-cell">
                  <div className="metric-label">Preserved</div>
                  <div className="metric-value" style={{ color: "var(--status-green)" }}>
                    {String(impact.summary.satisfied_commitments ?? 0).padStart(2, "0")}
                  </div>
                  <div className="metric-sub">Verified compliant</div>
                </div>
                <div className="metric-cell">
                  <div className="metric-label">Violated</div>
                  <div className="metric-value" style={{ color: "var(--status-red)" }}>
                    {String(impact.summary.violated_commitments ?? 0).padStart(2, "0")}
                  </div>
                  <div className="metric-sub">Requires PO amendment</div>
                </div>
                <div className="metric-cell">
                  <div className="metric-label">Unresolved</div>
                  <div className="metric-value" style={{ color: "var(--status-amber)" }}>
                    {String(impact.summary.unresolved_commitments ?? 0).padStart(2, "0")}
                  </div>
                  <div className="metric-sub">{impact.rfi_drafts.length} targeted RFI(s)</div>
                </div>
                <div className="metric-cell">
                  <div className="metric-label">Recovery Cost</div>
                  <div className="metric-value">
                    {recPlan
                      ? formatUsdShort(recPlan.direct_cost_cents + recPlan.disruption_cost_cents)
                      : recovery.status}
                  </div>
                  <div className="metric-sub">
                    {recPlan ? `+${recPlan.delay_days}d delay · ${recovery.pareto_frontier.length} Pareto plans` : "Check constraints"}
                  </div>
                </div>
                <div className="metric-cell">
                  <div className="metric-label">Material Revisions</div>
                  <div className="metric-value" style={{ color: "var(--copper)" }}>
                    {String(delta.summary.material ?? 0).padStart(2, "0")}
                  </div>
                  <div className="metric-sub">+{delta.summary.equivalent_rewrite ?? 0} equiv. rewrites filtered</div>
                </div>
              </div>

              <div className="panel">
                <div className="panel-header">
                  <div>
                    <h3 className="panel-title">Commitment Compliance Matrix (3-State Selective Propagation)</h3>
                    <div style={{ fontSize: 12, color: "var(--ink-muted)", marginTop: 2 }}>
                      Confidence estimates decision correctness from source completeness, alignment &amp; SHA-256
                      verification. High confidence in <span className="mono">UNRESOLVED</span> reflects certainty that
                      evidence is missing—not compliance.
                    </div>
                  </div>
                </div>
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Order / Equipment</th>
                      <th>Requirement</th>
                      <th>Observed vs. Required</th>
                      <th>Status</th>
                      <th>Next Action</th>
                      <th>Confidence</th>
                      <th>Evidence</th>
                    </tr>
                  </thead>
                  <tbody>
                    {impact.evaluations.map((ev) => (
                      <tr key={ev.eval_id}>
                        <td>
                          <div className="mono" style={{ fontWeight: 700, color: "var(--deep-ink)" }}>
                            {ev.po_id}
                          </div>
                          <div style={{ fontSize: 12, color: "var(--ink-muted)" }}>{ev.equipment_id}</div>
                        </td>
                        <td className="mono">{ev.requirement_id}</td>
                        <td className="mono">
                          {ev.observed_value !== null ? `${ev.observed_value} ${ev.observed_unit ?? ""}` : "MISSING"}{" "}
                          <span style={{ color: "var(--ink-muted)" }}>/</span>{" "}
                          {String(ev.required_value ?? "")} {ev.required_unit ?? ""}
                        </td>
                        <td>
                          <span className="status-inline">
                            <span
                              className="status-dot"
                              style={{ backgroundColor: statusDotColor(ev.compliance_state) }}
                            />
                            <span>{ev.compliance_state}</span>
                          </span>
                        </td>
                        <td>
                          {(() => {
                            const actions: React.ReactNode[] = [];
                            if (ev.procurement_amendment_required) {
                              actions.push(
                                <span key="amend" style={{ color: "var(--status-red)", fontWeight: 600, fontSize: 12 }}>
                                  Amend PO
                                </span>
                              );
                            }
                            if (ev.revalidation_required) {
                              actions.push(
                                <span key="reval" style={{ color: "var(--forest-slate)", fontWeight: 600, fontSize: 12 }}>
                                  Revalidate (Admin)
                                </span>
                              );
                            }
                            if (ev.finding.escalate) {
                              actions.push(
                                <span key="rfi" style={{ color: "var(--status-amber)", fontWeight: 600, fontSize: 12 }}>
                                  Request evidence
                                </span>
                              );
                            }
                            if (actions.length === 0) {
                              return <span style={{ color: "var(--ink-muted)", fontSize: 12 }}>Preserve</span>;
                            }
                            return (
                              <div style={{ display: "flex", gap: 6, flexWrap: "wrap", alignItems: "center" }}>
                                {actions.map((act, idx) => (
                                  <React.Fragment key={idx}>
                                    {idx > 0 && <span style={{ color: "var(--ink-muted)" }}>·</span>}
                                    {act}
                                  </React.Fragment>
                                ))}
                              </div>
                            );
                          })()}
                        </td>
                        <td className="mono">
                          {ev.finding.confidence !== null ? `${(ev.finding.confidence * 100).toFixed(0)}%` : "—"} (
                          {ev.finding.confidence_type === "calibrated" ? "cal" : "raw"})
                        </td>
                        <td>
                          <button
                            className="btn"
                            style={{ height: 26, fontSize: 11.5, padding: "0 10px" }}
                            onClick={() =>
                              setDrawer({
                                title: `${ev.po_id} · ${ev.equipment_id}`,
                                evidence: ev.finding.evidence,
                                validations: ev.finding.evidence_validations,
                              })
                            }
                          >
                            Verify ({ev.finding.evidence_validation_status})
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          )}

          {activeTab === "revisions" && delta && impact && (
            <>
              <div className="editorial-header">
                <div>
                  <div className="editorial-eyebrow">Semantic Clause Comparison</div>
                  <h2 className="editorial-title">Revision Intelligence — Side-by-Side Clause Alignment</h2>
                  <p className="editorial-sub">
                    {delta.precedence_notes.join(" ") ||
                      "Select any revision row to trace affected procurement commitments and source wording."}
                  </p>
                </div>
                <select
                  aria-label="Filter Change Categories"
                  className="select-input"
                  value={revFilter}
                  onChange={(e) => setRevFilter(e.target.value)}
                >
                  <option value="ALL">All Change Categories</option>
                  <option value="MATERIAL">Material Changes Only</option>
                  <option value="EQUIVALENT_REWRITE">Equivalent Rewrites</option>
                  <option value="EDITORIAL">Editorial Changes</option>
                  <option value="AMBIGUOUS">Ambiguous / Conflicting</option>
                </select>
              </div>

              <div className="panel">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Parameter &amp; Semantics</th>
                      <th>Category</th>
                      <th>Original Requirement</th>
                      <th>Revised / Effective</th>
                      <th>Explanation</th>
                      <th>Source</th>
                    </tr>
                  </thead>
                  <tbody>
                    {delta.changes
                      .filter((c) => revFilter === "ALL" || c.change_category === revFilter)
                      .map((c) => {
                        const reqId =
                          c.revised_requirement?.requirement_id ?? c.original_requirement?.requirement_id ?? null;
                        const isSelected = effectiveSelectedReqId === reqId;
                        const isChanged =
                          c.change_category === "MATERIAL" || c.change_category === "AMBIGUOUS";
                        return (
                          <tr
                            key={c.change_id}
                            className={isSelected ? "row-selected" : undefined}
                            style={{ cursor: "pointer" }}
                            onClick={() => setSelectedReqId(reqId)}
                          >
                            <td>
                              <div style={{ fontWeight: 700, color: "var(--deep-ink)" }}>{c.parameter}</div>
                              <div className="mono" style={{ fontSize: 11, color: "var(--ink-muted)" }}>
                                {c.rating_semantic}
                                {c.compound_group_id ? ` · ${c.compound_group_id}` : ""}
                              </div>
                            </td>
                            <td>
                              <span
                                className={`badge ${c.change_category === "MATERIAL"
                                  ? "badge-red"
                                  : c.change_category === "AMBIGUOUS"
                                    ? "badge-amber"
                                    : "badge-green"
                                  }`}
                              >
                                {c.change_category}
                                {c.material_subtype !== "NONE" ? ` (${c.material_subtype})` : ""}
                              </span>
                              {c.precedence_applied && (
                                <div className="mono" style={{ fontSize: 10.5, marginTop: 4, color: "var(--copper)" }}>
                                  Rule: {c.precedence_applied}
                                </div>
                              )}
                            </td>
                            <td className="mono">
                              {c.original_requirement
                                ? `${c.original_requirement.clause_number}: ${c.original_requirement.operator} ${c.original_requirement.value} ${c.original_requirement.unit ?? ""}`
                                : "—"}
                            </td>
                            <td
                              className="mono"
                              style={isChanged ? { color: "#8a5126", fontWeight: 700 } : undefined}
                            >
                              {c.revised_requirement
                                ? `${c.revised_requirement.clause_number}: ${c.revised_requirement.operator} ${c.revised_requirement.value} ${c.revised_requirement.unit ?? ""}`
                                : "—"}
                            </td>
                            <td style={{ color: "var(--graphite)" }}>{c.explanation}</td>
                            <td>
                              <button
                                className="btn"
                                style={{ height: 26, fontSize: 11.5, padding: "0 10px" }}
                                onClick={(e) => {
                                  e.stopPropagation();
                                  setDrawer({ title: c.parameter, evidence: c.evidence });
                                }}
                              >
                                Quotes ({c.evidence.length})
                              </button>
                            </td>
                          </tr>
                        );
                      })}
                  </tbody>
                </table>

                {effectiveSelectedReqId && (
                  <div
                    style={{
                      marginTop: 16,
                      paddingTop: 14,
                      borderTop: "1px solid var(--hairline)",
                      display: "grid",
                      gridTemplateColumns: "1fr 1fr",
                      gap: 16,
                    }}
                  >
                    <div>
                      <div style={{ fontWeight: 700, fontSize: 12.5, marginBottom: 8 }}>
                        Linked Procurement Commitments for <span className="mono">{effectiveSelectedReqId}</span>
                      </div>
                      <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                        {impact.evaluations
                          .filter((ev) => ev.requirement_id === effectiveSelectedReqId)
                          .map((ev) => (
                            <span
                              key={ev.eval_id}
                              className={`badge ${ev.compliance_state === "SATISFIED"
                                ? "badge-green"
                                : ev.compliance_state === "VIOLATED"
                                  ? "badge-red"
                                  : "badge-amber"
                                }`}
                            >
                              {ev.po_id} ({ev.equipment_id}): {ev.compliance_state}
                            </span>
                          ))}
                      </div>
                    </div>
                    {selectedChange && selectedChange.evidence.length > 0 && (
                      <div>
                        <div style={{ fontWeight: 700, fontSize: 12.5, marginBottom: 6 }}>
                          Active Clause Verbatim Excerpt
                        </div>
                        <div className="quote-box">
                          “{selectedChange.evidence[selectedChange.evidence.length - 1].quote}”
                        </div>
                      </div>
                    )}
                  </div>
                )}
              </div>
            </>
          )}

          {activeTab === "ripple" && impact && (
            <RippleGraphView
              impact={impact}
              onInspectEvidence={(title, ev) => setDrawer({ title, evidence: ev })}
            />
          )}

          {activeTab === "recovery" && recovery && (
            <RecoveryIntelligenceView
              recovery={recovery}
              onInspectEvidence={(title, ev) => setDrawer({ title, evidence: ev })}
            />
          )}

          {activeTab === "schedule" && recovery && <ScheduleGanttView recovery={recovery} />}

          {activeTab === "simulator" && bundle && recovery && (
            <CounterfactualSimulatorView bundle={bundle} baselineRecovery={recovery} />
          )}

          {activeTab === "vault" && bundle && <EvidenceVaultView bundle={bundle} />}

          {activeTab === "review" && bundle && job && (
            <HumanReviewView
              projectId={bundle.project_id}
              job={job}
              initialReviews={reviews}
              onInspectEvidence={(title, ev) => setDrawer({ title, evidence: ev })}
            />
          )}

          {activeTab === "console" && job && <AgentConsoleView job={job} />}

          {activeTab === "benchmarks" && <BenchmarkLabView />}

          {activeTab === "upload" && (
            <ByodUploadView
              onProjectCreated={(newId) => {
                fetchProjects().then(setProjects);
                setSelectedId(newId);
                loadProjectAndAnalyze(newId);
                setActiveTab("overview");
              }}
            />
          )}
        </main>
      </div>

      {drawer && (
        <EvidenceDrawer
          projectId={selectedId}
          title={drawer.title}
          evidence={drawer.evidence}
          validations={drawer.validations}
          onClose={() => setDrawer(null)}
        />
      )}
    </div>
  );
}

export default App;
