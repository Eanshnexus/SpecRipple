import React, { useEffect, useState } from "react";
import {
  Activity,
  AlertTriangle,
  ArrowLeft,
  BarChart3,
  CalendarClock,
  CheckCircle2,
  Coins,
  FileCheck2,
  GitCompareArrows,
  HelpCircle,
  Layers,
  Network,
  ShieldAlert,
  ShieldCheck,
  Sliders,
  TrendingUp,
  Upload,
} from "lucide-react";
import {
  fetchHealth,
  fetchProjectDetails,
  fetchProjects,
  runAnalyzeProject,
} from "./api";
import { EvidenceDrawer } from "./components/EvidenceDrawer";
import { LandingPage, SpecRippleMark } from "./components/LandingPage";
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
  CommitmentEvaluation,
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

const VALID_TABS: TabId[] = [
  "overview",
  "revisions",
  "ripple",
  "recovery",
  "schedule",
  "simulator",
  "vault",
  "review",
  "console",
  "benchmarks",
  "upload",
];

function parseLocationState(): { surface: "landing" | "workspace"; tab: TabId } {
  if (typeof window === "undefined") return { surface: "landing", tab: "overview" };
  const h = (window.location.hash || "").replace(/^#/, "");
  if (h === "workspace") return { surface: "workspace", tab: "overview" };
  if (h.startsWith("workspace/")) {
    const maybe = h.slice("workspace/".length) as TabId;
    if (VALID_TABS.includes(maybe)) return { surface: "workspace", tab: maybe };
    return { surface: "workspace", tab: "overview" };
  }
  return { surface: "landing", tab: "overview" };
}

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

function SidebarBlueprint() {
  return (
    <div className="sidebar-blueprint" aria-hidden="true">
      <svg viewBox="0 0 236 120" fill="none" xmlns="http://www.w3.org/2000/svg" preserveAspectRatio="none">
        <path d="M0 98L58 64L124 88L192 42L236 62" stroke="#2D4A42" strokeWidth="1" />
        <path d="M0 116L68 82L134 104L204 58L236 74" stroke="#B87543" strokeOpacity="0.28" strokeWidth="0.9" />
        <path d="M58 64V120M124 88V120M192 42V120" stroke="#29443C" strokeOpacity="0.6" strokeWidth="0.8" />
        <circle cx="192" cy="42" r="2.2" fill="#B87543" fillOpacity="0.45" />
      </svg>
    </div>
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

function countWord(n: number, capitalize = false): string {
  const words = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"];
  const raw = n >= 0 && n < words.length ? words[n] : String(n);
  return capitalize ? raw.charAt(0).toUpperCase() + raw.slice(1) : raw;
}

function formatDecisionHeadline(satisfied: number, violated: number, unresolved: number): string {
  if (violated === 0 && unresolved === 0) {
    return `All ${countWord(satisfied)} evaluated purchase order${satisfied === 1 ? "" : "s"} can be preserved without amendment.`;
  }
  const head =
    violated > 0
      ? `${countWord(violated, true)} purchase order${violated === 1 ? " requires" : "s require"} corrective action.`
      : "No purchase orders require technical amendment.";
  const clauses: string[] = [];
  if (satisfied > 0) {
    clauses.push(`${countWord(satisfied, true)} can be preserved`);
  }
  if (unresolved > 0) {
    clauses.push(`${countWord(unresolved, clauses.length === 0)} await${unresolved === 1 ? "s" : ""} additional supplier evidence`);
  }
  if (clauses.length === 0) return head;
  return `${head} ${clauses.join(", and ")}.`;
}

function severityRank(state: string): number {
  if (state === "VIOLATED") return 0;
  if (state === "UNRESOLVED") return 1;
  return 2;
}

function statusDotColor(state: string): string {
  if (state === "SATISFIED") return "var(--status-green)";
  if (state === "VIOLATED") return "var(--status-red)";
  return "var(--status-amber)";
}

function evidenceButtonLabel(status: string): string {
  if (status === "verified_verbatim") return "View verified evidence";
  if (status === "verified_normalized") return "View normalized evidence";
  if (status === "missing_source") return "Inspect missing source";
  return "Inspect evidence";
}

export function App() {
  const initialLoc = parseLocationState();
  const [surface, setSurface] = useState<"landing" | "workspace">(initialLoc.surface);
  const [activeTab, setActiveTab] = useState<TabId>(initialLoc.tab);
  const [projects, setProjects] = useState<ProjectSummary[]>([]);
  const [selectedId, setSelectedId] = useState<string>("");
  const [bundle, setBundle] = useState<ProjectBundleData | null>(null);
  const [job, setJob] = useState<JobRecord | null>(null);
  const [reviews, setReviews] = useState<HumanReviewItem[]>([]);
  const [loading, setLoading] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [publicDemo, setPublicDemo] = useState<boolean>(false);

  const [revFilter, setRevFilter] = useState<string>("ALL");
  const [matrixFilter, setMatrixFilter] = useState<"ALL" | "ACTION" | "VIOLATED" | "UNRESOLVED" | "SATISFIED">("ALL");
  const [selectedReqId, setSelectedReqId] = useState<string | null>(null);

  const [drawer, setDrawer] = useState<{
    title: string;
    evidence: EvidenceItem[];
    validations?: EvidenceValidationResult[];
  } | null>(null);

  const navigateWorkspace = (tab: TabId = "overview") => {
    setSurface("workspace");
    setActiveTab(tab);
    window.location.hash = `#workspace/${tab}`;
  };

  const navigateLanding = () => {
    setSurface("landing");
    window.location.hash = "#landing";
  };

  useEffect(() => {
    const onHash = () => {
      const next = parseLocationState();
      setSurface(next.surface);
      setActiveTab(next.tab);
    };
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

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
    fetchHealth()
      .then((h) => setPublicDemo(Boolean(h.public_demo_mode)))
      .catch(() => {});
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

  if (surface === "landing") {
    return (
      <LandingPage
        onLaunchWorkspace={(tab) => {
          navigateWorkspace(tab ?? "overview");
        }}
      />
    );
  }

  // Human-readable requirement descriptors keyed by requirement_id
  const reqInfoById = new Map<string, { label: string; clause: string | null }>();
  for (const ch of delta?.changes ?? []) {
    for (const req of [ch.revised_requirement, ch.original_requirement]) {
      if (!req) continue;
      const prettyParam = (req.parameter || ch.parameter)
        .replace(/_/g, " ")
        .replace(/\b\w/g, (m) => m.toUpperCase());
      reqInfoById.set(req.requirement_id, {
        label: prettyParam,
        clause: req.clause_number ? `Clause ${req.clause_number}` : null,
      });
    }
  }

  // Unique POs vs requirement-to-commitment links & severity-prioritized grouped evaluations
  const allEvaluations = impact?.evaluations ?? [];
  const uniquePoCount =
    bundle && bundle.purchase_orders.length > 0
      ? bundle.purchase_orders.length
      : new Set(allEvaluations.map((e) => e.po_id ?? e.equipment_id)).size;

  const poMetaById = new Map((bundle?.purchase_orders ?? []).map((p) => [p.po_id, p]));

  const filteredEvaluations = allEvaluations.filter((ev) => {
    if (matrixFilter === "ALL") return true;
    if (matrixFilter === "ACTION") return ev.compliance_state !== "SATISFIED";
    return ev.compliance_state === matrixFilter;
  });

  const poGroupsMap = new Map<string, CommitmentEvaluation[]>();
  for (const ev of filteredEvaluations) {
    const key = ev.po_id ?? ev.equipment_id;
    const list = poGroupsMap.get(key) ?? [];
    list.push(ev);
    poGroupsMap.set(key, list);
  }

  const orderedRows: Array<{ ev: CommitmentEvaluation; isGroupStart: boolean; groupSize: number; poSupplier?: string }> = [];
  const sortedGroups = Array.from(poGroupsMap.entries()).sort((a, b) => {
    const minRankA = Math.min(...a[1].map((x) => severityRank(x.compliance_state)));
    const minRankB = Math.min(...b[1].map((x) => severityRank(x.compliance_state)));
    if (minRankA !== minRankB) return minRankA - minRankB;
    return a[0].localeCompare(b[0]);
  });
  for (const [poKey, items] of sortedGroups) {
    items.sort((x, y) => {
      const rDiff = severityRank(x.compliance_state) - severityRank(y.compliance_state);
      return rDiff !== 0 ? rDiff : x.requirement_id.localeCompare(y.requirement_id);
    });
    const meta = poMetaById.get(poKey);
    items.forEach((ev, idx) => {
      orderedRows.push({
        ev,
        isGroupStart: idx === 0,
        groupSize: items.length,
        poSupplier: meta?.supplier,
      });
    });
  }

  const satPoCount = impact?.summary.satisfied_commitments ?? 0;
  const vioPoCount = impact?.summary.violated_commitments ?? 0;
  const unresPoCount = impact?.summary.unresolved_commitments ?? 0;

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="sidebar-brand">
          <button
            type="button"
            className="sidebar-brand-btn"
            onClick={navigateLanding}
            title="Return to SpecRipple Landing Page"
          >
            <div className="brand-lockup">
              <SpecRippleMark size={28} />
              <h1>SpecRipple</h1>
            </div>
            <p>Procurement Intelligence</p>
            <span className="sidebar-home-hint">
              <ArrowLeft size={11} /> Product Home
            </span>
          </button>
        </div>
        <nav className="nav-list" aria-label="Primary Navigation">
          {NAV_GROUPS.map((grp) => (
            <div className="nav-group" key={grp.group}>
              <div className="nav-group-label">{grp.group}</div>
              {grp.items.map((t) => (
                <button
                  key={t.id}
                  className={`nav-btn ${activeTab === t.id ? "active" : ""}`}
                  onClick={() => navigateWorkspace(t.id)}
                >
                  {t.icon}
                  <span>{t.label}</span>
                </button>
              ))}
            </div>
          ))}
        </nav>
        <SidebarBlueprint />
      </aside>

      <div className="main-area">
        <header className="topbar">
          <div className="topbar-left">
            <div className="topbar-breadcrumb">
              <button
                type="button"
                onClick={navigateLanding}
                style={{
                  background: "none",
                  border: "none",
                  padding: 0,
                  cursor: "pointer",
                  color: "var(--copper)",
                  fontWeight: 600,
                  fontSize: 12,
                }}
              >
                Product Home
              </button>
              <span>/</span>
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
          {publicDemo && (
            <div className="callout-banner callout-hypothetical">
              <strong>Public Demonstration Notice:</strong> Restricted read-only synthetic{" "}
              <strong>Project Meridian</strong> environment. External AI inference, custom document uploads, shared
              persisted edits, and MCP runtime endpoints are disabled on this public host.
            </div>
          )}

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
                    {delta.summary.material ?? 0} material engineering revision(s) evaluated across{" "}
                    <strong>{uniquePoCount}</strong> unique purchase order(s) ({allEvaluations.length}{" "}
                    requirement-to-commitment links). Baseline completion Day{" "}
                    <span className="mono">{bundle.baseline_completion_day}</span> · Budget cap{" "}
                    <span className="mono">${(bundle.budget_cap_cents / 100).toLocaleString()}</span>.
                  </p>
                </div>
                <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap", flexShrink: 0 }}>
                  <button className="btn" onClick={() => navigateWorkspace("ripple")}>
                    Inspect Ripple Graph
                  </button>
                  <button className="btn" onClick={() => navigateWorkspace("review")}>
                    Review Outstanding RFIs ({impact.rfi_drafts.length})
                  </button>
                  <button className="btn btn-copper" onClick={() => navigateWorkspace("recovery")}>
                    View Recovery Plan
                  </button>
                </div>
              </div>

              <div className="decision-briefing">
                <div className="decision-kicker">
                  {vioPoCount > 0 || unresPoCount > 0 ? "DECISION REQUIRED" : "PROCUREMENT ALIGNED"}
                </div>
                <div className="decision-headline">
                  {formatDecisionHeadline(satPoCount, vioPoCount, unresPoCount)}
                </div>
                <div className="decision-detail">
                  <strong>Operational Assessment Summary:</strong> Detected{" "}
                  <strong>{delta.summary.material ?? 0}</strong> material change(s) and filtered{" "}
                  <strong>{delta.summary.equivalent_rewrite ?? 0}</strong> equivalent rewrite(s) across{" "}
                  <strong>{uniquePoCount}</strong> purchase order(s). <strong>{satPoCount}</strong> purchase order(s)
                  are safely preserved, <strong>{vioPoCount}</strong> require corrective recovery, and{" "}
                  <strong>{unresPoCount}</strong> remain <span className="mono">UNRESOLVED</span> pending{" "}
                  {impact.rfi_drafts.length} targeted RFI(s).{" "}
                  {recovery.partial_recovery
                    ? "Recovery readiness is CONDITIONAL / PARTIAL until open RFIs are resolved."
                    : ""}
                </div>
              </div>

              <div className="kpi-grid">
                <div className="kpi-card">
                  <div className="kpi-head">
                    <ShieldCheck size={15} color="#34765C" />
                    <div className="kpi-label">Preserved POs</div>
                  </div>
                  <div className="kpi-value" style={{ color: "var(--status-green)" }}>
                    {String(satPoCount).padStart(2, "0")}
                  </div>
                  <div className="kpi-sub">Verified compliant orders</div>
                </div>

                <div className="kpi-card">
                  <div className="kpi-head">
                    <AlertTriangle size={15} color="#B4473E" />
                    <div className="kpi-label">Violated POs</div>
                  </div>
                  <div className="kpi-value" style={{ color: "var(--status-red)" }}>
                    {String(vioPoCount).padStart(2, "0")}
                  </div>
                  <div className="kpi-sub">Requires PO amendment</div>
                </div>

                <div className="kpi-card">
                  <div className="kpi-head">
                    <HelpCircle size={15} color="#B68A32" />
                    <div className="kpi-label">Unresolved POs</div>
                  </div>
                  <div className="kpi-value" style={{ color: "var(--status-amber)" }}>
                    {String(unresPoCount).padStart(2, "0")}
                  </div>
                  <div className="kpi-sub">{impact.rfi_drafts.length} targeted RFI(s) drafted</div>
                </div>

                <div className="kpi-card">
                  <div className="kpi-head">
                    <Coins size={15} color="#182724" />
                    <div className="kpi-label">Recovery Expenditure</div>
                  </div>
                  <div className="kpi-value">
                    {recPlan
                      ? formatUsdShort(recPlan.direct_cost_cents + recPlan.disruption_cost_cents)
                      : recovery.status}
                  </div>
                  <div className="kpi-sub">
                    {recPlan ? `+${recPlan.delay_days}d delay · ${recovery.pareto_frontier.length} Pareto plans` : "Check constraints"}
                  </div>
                </div>

                <div className="kpi-card">
                  <div className="kpi-head">
                    <TrendingUp size={15} color="#B87543" />
                    <div className="kpi-label">Total Modelled Impact</div>
                  </div>
                  <div className="kpi-value" style={{ color: "var(--copper)" }}>
                    {recPlan ? formatUsdShort(recPlan.total_impact_cents) : recovery.status}
                  </div>
                  <div className="kpi-sub">
                    {recPlan ? "Direct + disruption + delay penalty" : "See Pareto plans"}
                  </div>
                </div>

                <div className="kpi-card">
                  <div className="kpi-head">
                    <Layers size={15} color="#182724" />
                    <div className="kpi-label">Material Revisions</div>
                  </div>
                  <div className="kpi-value">
                    {String(delta.summary.material ?? 0).padStart(2, "0")}
                  </div>
                  <div className="kpi-sub">+{delta.summary.equivalent_rewrite ?? 0} equiv. rewrites filtered</div>
                </div>
              </div>

              <div className="panel">
                <div className="panel-header">
                  <div style={{ flex: "1 1 420px", minWidth: 0 }}>
                    <h3 className="panel-title">
                      Commitment Compliance Matrix ({allEvaluations.length} Requirement Links Across {uniquePoCount}{" "}
                      Purchase Orders)
                    </h3>
                    <div style={{ fontSize: 12, color: "var(--ink-muted)", marginTop: 3 }}>
                      Grouped by purchase order with violated and unresolved findings prioritized first. Classification
                      confidence reflects evidence completeness, alignment, and SHA-256 provenance—not the probability
                      that equipment is technically compliant.
                    </div>
                  </div>
                  <div style={{ display: "flex", gap: 6, flexWrap: "wrap", alignItems: "center" }}>
                    {(
                      [
                        { id: "ALL", label: `All (${allEvaluations.length})` },
                        {
                          id: "ACTION",
                          label: `Action Needed (${allEvaluations.filter((e) => e.compliance_state !== "SATISFIED").length})`,
                        },
                        {
                          id: "VIOLATED",
                          label: `Violated (${allEvaluations.filter((e) => e.compliance_state === "VIOLATED").length})`,
                        },
                        {
                          id: "UNRESOLVED",
                          label: `Unresolved (${allEvaluations.filter((e) => e.compliance_state === "UNRESOLVED").length})`,
                        },
                        {
                          id: "SATISFIED",
                          label: `Satisfied (${allEvaluations.filter((e) => e.compliance_state === "SATISFIED").length})`,
                        },
                      ] as const
                    ).map((f) => (
                      <button
                        key={f.id}
                        type="button"
                        className={`btn ${matrixFilter === f.id ? "btn-primary" : ""}`}
                        style={{ height: 27, fontSize: 11.5, padding: "0 10px" }}
                        onClick={() => setMatrixFilter(f.id)}
                      >
                        {f.label}
                      </button>
                    ))}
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
                    {orderedRows.map(({ ev, isGroupStart, groupSize, poSupplier }) => {
                      const reqMeta = reqInfoById.get(ev.requirement_id);
                      const fallbackReqName = ev.requirement_id.replace(/^.*?-(?=REQ)/i, "");
                      return (
                        <tr
                          key={ev.eval_id}
                          style={
                            isGroupStart
                              ? { borderTop: "1px solid var(--hairline-strong)" }
                              : undefined
                          }
                        >
                          <td>
                            {isGroupStart ? (
                              <>
                                <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
                                  <span className="mono" style={{ fontWeight: 700, color: "var(--deep-ink)" }}>
                                    {ev.po_id ?? ev.equipment_id}
                                  </span>
                                  <span style={{ fontSize: 11, color: "var(--ink-muted)" }}>
                                    ({groupSize} link{groupSize === 1 ? "" : "s"})
                                  </span>
                                </div>
                                <div style={{ fontSize: 12, color: "var(--graphite)" }}>
                                  {ev.equipment_id}
                                  {poSupplier ? ` · ${poSupplier}` : ""}
                                </div>
                              </>
                            ) : (
                              <div className="mono" style={{ fontSize: 11.5, color: "var(--ink-muted)", paddingLeft: 8 }}>
                                ↳ {ev.po_id ?? ev.equipment_id} · {ev.equipment_id}
                              </div>
                            )}
                          </td>
                          <td title={ev.requirement_id}>
                            <div style={{ fontWeight: 600, color: "var(--deep-ink)" }}>
                              {reqMeta ? reqMeta.label : fallbackReqName}
                            </div>
                            <div className="mono" style={{ fontSize: 11, color: "var(--ink-muted)" }}>
                              {reqMeta?.clause ? `${reqMeta.clause} · ` : ""}
                              {ev.requirement_id}
                            </div>
                          </td>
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
                              title={`Verification status: ${ev.finding.evidence_validation_status}`}
                              style={{ height: 26, fontSize: 11.5, padding: "0 10px" }}
                              onClick={() =>
                                setDrawer({
                                  title: `${ev.po_id ?? ev.equipment_id} · ${ev.equipment_id}`,
                                  evidence: ev.finding.evidence,
                                  validations: ev.finding.evidence_validations,
                                })
                              }
                            >
                              {evidenceButtonLabel(ev.finding.evidence_validation_status)}
                            </button>
                          </td>
                        </tr>
                      );
                    })}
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
              publicDemo={publicDemo}
              onInspectEvidence={(title, ev) => setDrawer({ title, evidence: ev })}
            />
          )}

          {activeTab === "console" && job && <AgentConsoleView job={job} publicDemo={publicDemo} />}

          {activeTab === "benchmarks" && <BenchmarkLabView />}

          {activeTab === "upload" && (
            <ByodUploadView
              publicDemo={publicDemo}
              onProjectCreated={(newId) => {
                fetchProjects().then(setProjects);
                setSelectedId(newId);
                loadProjectAndAnalyze(newId);
                navigateWorkspace("overview");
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
