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

const NAV_GROUPS: Array<{
  group: string;
  items: Array<{ id: TabId; label: string; icon: React.ReactNode }>;
}> = [
  {
    group: "Project Assessment",
    items: [
      { id: "overview", label: "Project Overview", icon: <Layers size={15} /> },
      { id: "revisions", label: "Revision Intelligence", icon: <GitCompareArrows size={15} /> },
    ],
  },
  {
    group: "Recovery & Controls",
    items: [
      { id: "ripple", label: "Ripple Graph", icon: <Network size={15} /> },
      { id: "recovery", label: "Recovery Intelligence", icon: <CheckCircle2 size={15} /> },
      { id: "schedule", label: "Schedule Intelligence", icon: <CalendarClock size={15} /> },
      { id: "simulator", label: "Counterfactual Sim", icon: <Sliders size={15} /> },
    ],
  },
  {
    group: "Evidence & Review",
    items: [
      { id: "vault", label: "Evidence Vault", icon: <FileCheck2 size={15} /> },
      { id: "review", label: "Human Review & RFIs", icon: <ShieldAlert size={15} /> },
    ],
  },
  {
    group: "Platform & Evaluation",
    items: [
      { id: "console", label: "Agent & MCP Console", icon: <Activity size={15} /> },
      { id: "benchmarks", label: "Benchmark Lab", icon: <BarChart3 size={15} /> },
      { id: "upload", label: "Bring Your Own Docs", icon: <Upload size={15} /> },
    ],
  },
];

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
    fetchHealth().then(setHealth).catch(() => {});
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

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="sidebar-brand">
          <h1>SpecRipple</h1>
          <p>Procurement Change Intelligence</p>
        </div>
        <nav className="nav-list" aria-label="Primary Navigation">
          {NAV_GROUPS.map((grp) => (
            <div key={grp.group}>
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
            </div>
          ))}
        </nav>
        <div className="sidebar-footer">
          <div>Mode: {health?.offline_mode ? "Offline Deterministic + NLP" : "Hybrid"}</div>
          <div className="mono" style={{ marginTop: 3 }}>ECMR v0.3 · 9 MCP Tools</div>
        </div>
      </aside>

      <div className="main-area">
        <header className="topbar">
          <div className="topbar-left">
            <label style={{ fontSize: 12, fontWeight: 700, color: "var(--ink-secondary)" }}>
              Project:
              <select
                className="select-input"
                style={{ marginLeft: 8 }}
                value={selectedId}
                onChange={(e) => {
                  setSelectedId(e.target.value);
                  loadProjectAndAnalyze(e.target.value);
                }}
              >
                {projects.slice(0, 30).map((p) => (
                  <option key={p.project_id} value={p.project_id}>
                    {p.project_name} [{p.split}]
                  </option>
                ))}
              </select>
            </label>
            {bundle && (
              <span className={`badge ${bundle.synthetic ? "badge-blue" : "badge-green"}`}>
                {bundle.synthetic ? "SYNTHETIC DEMO PROJECT" : "USER UPLOADED PROJECT"}
              </span>
            )}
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
              <div className="panel">
                <div className="panel-header">
                  <div>
                    <h2 className="panel-title">{bundle.project_name}</h2>
                    <div style={{ fontSize: 12, color: "var(--ink-secondary)" }}>
                      Project ID: <span className="mono">{bundle.project_id}</span> · Baseline Completion:{" "}
                      <span className="mono">Day {bundle.baseline_completion_day}</span> · Budget Cap:{" "}
                      <span className="mono">${(bundle.budget_cap_cents / 100).toLocaleString()}</span>
                    </div>
                  </div>
                  <span className="badge badge-green">Job: {job.status}</span>
                </div>

                <div className="kpi-grid">
                  <div className="kpi-card">
                    <div className="kpi-label">Material Revisions</div>
                    <div className="kpi-value">{delta.summary.material ?? 0}</div>
                    <div className="kpi-sub">
                      +{delta.summary.equivalent_rewrite ?? 0} equiv. rewrites filtered
                    </div>
                  </div>
                  <div className="kpi-card">
                    <div className="kpi-label">Violated Commitments</div>
                    <div className="kpi-value" style={{ color: "var(--status-red)" }}>
                      {impact.summary.violated_commitments ?? 0}
                    </div>
                    <div className="kpi-sub">Requires verified recovery</div>
                  </div>
                  <div className="kpi-card">
                    <div className="kpi-label">Safely Satisfied</div>
                    <div className="kpi-value" style={{ color: "var(--status-green)" }}>
                      {impact.summary.satisfied_commitments ?? 0}
                    </div>
                    <div className="kpi-sub">Preserved via selective propagation</div>
                  </div>
                  <div className="kpi-card">
                    <div className="kpi-label">Unresolved / RFIs</div>
                    <div className="kpi-value" style={{ color: "var(--status-amber)" }}>
                      {impact.summary.unresolved_commitments ?? 0}
                    </div>
                    <div className="kpi-sub">{impact.rfi_drafts.length} targeted RFI(s) drafted</div>
                  </div>
                  <div className="kpi-card">
                    <div className="kpi-label">Recommended Recovery</div>
                    <div className="kpi-value">
                      {recPlan
                        ? `$${((recPlan.direct_cost_cents + recPlan.disruption_cost_cents) / 100).toLocaleString()}`
                        : recovery.status}
                    </div>
                    <div className="kpi-sub">
                      {recPlan ? `+${recPlan.delay_days}d delay · ${recovery.pareto_frontier.length} Pareto plans` : "Check constraints"}
                    </div>
                  </div>
                </div>

                <div
                  className={`callout-banner ${recovery.partial_recovery ? "callout-hypothetical" : ""}`}
                  style={{ marginTop: 12 }}
                >
                  <strong>Operational Assessment Summary:</strong>{" "}
                  {impact.summary.violated_commitments ?? 0} purchase order(s) require corrective action;{" "}
                  {impact.summary.unresolved_commitments ?? 0} require additional supplier evidence (
                  {impact.rfi_drafts.length} RFI(s) drafted);{" "}
                  {impact.summary.satisfied_commitments ?? 0} verified compliant ({delta.summary.material ?? 0} material{" "}
                  revision(s), {delta.summary.equivalent_rewrite ?? 0} equivalent unit rewrite(s) filtered).{" "}
                  {recovery.partial_recovery
                    ? "Recovery plans resolve confirmed failures only; readiness stays CONDITIONAL / PARTIAL until open RFIs close."
                    : "All affected purchase orders have resolved evidence."}
                </div>
              </div>

              <div className="panel">
                <div className="panel-header">
                  <div>
                    <h2 className="panel-title">Commitment Compliance Matrix (3-State Selective Propagation)</h2>
                    <div style={{ fontSize: 11.5, color: "var(--ink-secondary)" }}>
                      Confidence estimates decision correctness from source completeness, alignment &amp; SHA-256
                      verification. High confidence in <span className="mono">UNRESOLVED</span> indicates certainty that
                      evidence is missing—not compliance.
                    </div>
                  </div>
                </div>
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>PO / Equipment</th>
                      <th>Requirement</th>
                      <th>Observed vs. Required</th>
                      <th>Compliance</th>
                      <th>Operational State</th>
                      <th>Confidence</th>
                      <th>Evidence</th>
                    </tr>
                  </thead>
                  <tbody>
                    {impact.evaluations.map((ev) => (
                      <tr key={ev.eval_id}>
                        <td>
                          <div className="mono" style={{ fontWeight: 700 }}>{ev.po_id}</div>
                          <div style={{ fontSize: 11.5, color: "var(--ink-secondary)" }}>{ev.equipment_id}</div>
                        </td>
                        <td className="mono">{ev.requirement_id}</td>
                        <td className="mono">
                          {ev.observed_value !== null ? `${ev.observed_value} ${ev.observed_unit ?? ""}` : "MISSING"} /{" "}
                          {String(ev.required_value ?? "")} {ev.required_unit ?? ""}
                        </td>
                        <td>
                          <span
                            className={`badge ${
                              ev.compliance_state === "SATISFIED"
                                ? "badge-green"
                                : ev.compliance_state === "VIOLATED"
                                  ? "badge-red"
                                  : "badge-amber"
                            }`}
                          >
                            {ev.compliance_state}
                          </span>
                        </td>
                        <td>
                          {ev.procurement_amendment_required && <span className="badge badge-red">AMEND PO</span>}{" "}
                          {ev.revalidation_required && <span className="badge badge-blue">REVALIDATE (ADMIN)</span>}{" "}
                          {ev.finding.escalate && <span className="badge badge-amber">RFI NEEDED</span>}
                        </td>
                        <td className="mono">
                          {ev.finding.confidence !== null ? `${(ev.finding.confidence * 100).toFixed(0)}%` : "—"} (
                          {ev.finding.confidence_type === "calibrated" ? "cal" : "raw"})
                        </td>
                        <td>
                          <button
                            className="btn"
                            style={{ height: 24, fontSize: 11 }}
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
            <div className="panel">
              <div className="panel-header">
                <div>
                  <h2 className="panel-title">Revision Intelligence — Side-by-Side Clause Alignment</h2>
                  <div style={{ fontSize: 12, color: "var(--ink-secondary)" }}>
                    {delta.precedence_notes.join(" ") || "Select a requirement row to highlight linked procurement commitments."}
                  </div>
                </div>
                <select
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

              <table className="data-table">
                <thead>
                  <tr>
                    <th>Parameter & Semantics</th>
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
                      const reqId = c.revised_requirement?.requirement_id ?? c.original_requirement?.requirement_id ?? null;
                      return (
                        <tr
                          key={c.change_id}
                          style={{
                            cursor: "pointer",
                            background: selectedReqId === reqId ? "#eaf0f4" : undefined,
                          }}
                          onClick={() => setSelectedReqId(reqId)}
                        >
                          <td>
                            <div style={{ fontWeight: 700 }}>{c.parameter}</div>
                            <div className="mono" style={{ fontSize: 11, color: "var(--ink-muted)" }}>
                              {c.rating_semantic}
                              {c.compound_group_id ? ` · ${c.compound_group_id}` : ""}
                            </div>
                          </td>
                          <td>
                            <span
                              className={`badge ${
                                c.change_category === "MATERIAL"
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
                              <div className="mono" style={{ fontSize: 10.5, marginTop: 3 }}>
                                Rule: {c.precedence_applied}
                              </div>
                            )}
                          </td>
                          <td className="mono tabular">
                            {c.original_requirement
                              ? `${c.original_requirement.clause_number}: ${c.original_requirement.operator} ${c.original_requirement.value} ${c.original_requirement.unit ?? ""}`
                              : "—"}
                          </td>
                          <td className="mono tabular" style={{ fontWeight: c.change_category === "MATERIAL" ? 700 : 400 }}>
                            {c.revised_requirement
                              ? `${c.revised_requirement.clause_number}: ${c.revised_requirement.operator} ${c.revised_requirement.value} ${c.revised_requirement.unit ?? ""}`
                              : "—"}
                          </td>
                          <td>{c.explanation}</td>
                          <td>
                            <button
                              className="btn"
                              style={{ height: 24, fontSize: 11 }}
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

              {selectedReqId && (
                <div style={{ marginTop: 14 }}>
                  <div style={{ fontWeight: 700, marginBottom: 6 }}>
                    Linked Procurement Commitments for <span className="mono">{selectedReqId}</span>:
                  </div>
                  <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                    {impact.evaluations
                      .filter((ev) => ev.requirement_id === selectedReqId)
                      .map((ev) => (
                        <span
                          key={ev.eval_id}
                          className={`badge ${
                            ev.compliance_state === "SATISFIED"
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
              )}
            </div>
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
