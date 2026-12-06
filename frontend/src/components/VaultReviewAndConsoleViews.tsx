import React, { useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { fetchBenchmarks, fetchDocumentContent, fetchMcpTools, submitHumanReview, uploadByodProject } from "../api";
import type {
  EvidenceItem,
  HumanReviewItem,
  JobRecord,
  ProjectBundleData,
} from "../types";

export const EvidenceVaultView: React.FC<{ bundle: ProjectBundleData }> = ({ bundle }) => {
  const [selectedFile, setSelectedFile] = useState<string>(bundle.documents[0]?.filename ?? "");
  const [docData, setDocData] = useState<Record<string, unknown> | null>(null);
  const [activePage, setActivePage] = useState<number>(1);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (bundle.documents.length > 0) {
      setSelectedFile(bundle.documents[0].filename);
      setActivePage(1);
    }
  }, [bundle]);

  useEffect(() => {
    if (!selectedFile) return;
    setLoading(true);
    fetchDocumentContent(bundle.project_id, selectedFile)
      .then((d) => {
        setDocData(d);
        setActivePage(1);
      })
      .finally(() => setLoading(false));
  }, [bundle.project_id, selectedFile]);

  const pages = Array.isArray(docData?.pages) ? (docData.pages as string[]) : null;
  const rows = Array.isArray(docData?.rows) ? (docData.rows as Array<Record<string, string>>) : null;

  return (
    <div className="two-col" style={{ gridTemplateColumns: "320px 1fr" }}>
      <div className="panel">
        <div className="panel-header">
          <h2 className="panel-title">Project Document Library</h2>
          <span className="badge badge-neutral">{bundle.documents.length}</span>
        </div>
        <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
          {bundle.documents.map((d) => (
            <button
              key={d.document_id}
              className="btn"
              style={{
                height: "auto",
                padding: "8px 10px",
                justifyContent: "space-between",
                borderColor: selectedFile === d.filename ? "var(--brand-blue)" : "var(--border-hairline)",
                background: selectedFile === d.filename ? "#eaf0f4" : "var(--bg-surface)",
              }}
              onClick={() => setSelectedFile(d.filename)}
            >
              <div style={{ textAlign: "left" }}>
                <div className="mono" style={{ fontWeight: 700 }}>{d.filename}</div>
                <div style={{ fontSize: 11, color: "var(--ink-muted)" }}>
                  {d.document_type} · v{d.document_version} · {d.synthetic ? "Synthetic" : "User Uploaded"}
                </div>
              </div>
              <span className="badge badge-green">SHA</span>
            </button>
          ))}
        </div>
      </div>

      <div className="panel">
        <div className="panel-header">
          <div>
            <h2 className="panel-title">{selectedFile || "Select a document"}</h2>
            {docData?.document_hash ? (
              <div className="mono" style={{ fontSize: 11, color: "var(--ink-muted)" }}>
                SHA-256: {String(docData.document_hash)}
              </div>
            ) : null}
          </div>
          {pages && pages.length > 1 && (
            <div style={{ display: "flex", gap: 6, alignItems: "center" }}>
              <button
                className="btn"
                disabled={activePage <= 1}
                onClick={() => setActivePage((p) => Math.max(1, p - 1))}
              >
                Prev
              </button>
              <span className="mono">
                Page {activePage} / {pages.length}
              </span>
              <button
                className="btn"
                disabled={activePage >= pages.length}
                onClick={() => setActivePage((p) => Math.min(pages.length, p + 1))}
              >
                Next
              </button>
            </div>
          )}
        </div>

        {loading ? (
          <div>Loading document content...</div>
        ) : pages ? (
          <pre className="quote-box" style={{ maxHeight: 520, overflowY: "auto" }}>
            {pages[activePage - 1] ?? ""}
          </pre>
        ) : rows ? (
          <div style={{ overflowX: "auto", maxHeight: 520 }}>
            <table className="data-table">
              <thead>
                <tr>
                  {(docData?.headers as string[] | undefined)?.map((h) => (
                    <th key={h}>{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {rows.map((r, i) => (
                  <tr key={i}>
                    {(docData?.headers as string[] | undefined)?.map((h) => (
                      <td key={h} className="mono">
                        {r[h]}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <pre className="quote-box" style={{ maxHeight: 520, overflowY: "auto" }}>
            {typeof docData?.text === "string" ? docData.text : ""}
          </pre>
        )}
      </div>
    </div>
  );
};

export const HumanReviewView: React.FC<{
  projectId: string;
  job: JobRecord;
  initialReviews: HumanReviewItem[];
  onInspectEvidence: (title: string, evidence: EvidenceItem[]) => void;
}> = ({ projectId, job, initialReviews, onInspectEvidence }) => {
  const [reviews, setReviews] = useState<HumanReviewItem[]>(initialReviews);
  const [notesMap, setNotesMap] = useState<Record<string, string>>({});

  useEffect(() => {
    setReviews(initialReviews);
  }, [initialReviews]);

  const rfis = job.impact_result?.rfi_drafts ?? [];
  const unresolvedEvals = (job.impact_result?.evaluations ?? []).filter((e) => e.compliance_state === "UNRESOLVED");

  const getDecision = (id: string) => reviews.find((r) => r.item_id === id)?.decision ?? "PENDING";

  const handleDecision = async (itemId: string, itemType: string, decision: string) => {
    const saved = await submitHumanReview(projectId, {
      item_id: itemId,
      item_type: itemType,
      decision,
      reviewer_name: "Procurement Manager",
      notes: notesMap[itemId] ?? "",
    });
    setReviews((prev) => [saved, ...prev.filter((x) => x.item_id !== itemId)]);
  };

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
      <div className="callout-banner">
        <strong>Governance Policy:</strong> SpecRipple drafts targeted RFIs and logs human acknowledgements in SQLite,
        but never sends external supplier communications automatically and never lets a review status silently override
        unresolved technical compliance requirements.
      </div>

      <div className="panel">
        <div className="panel-header">
          <h2 className="panel-title">Targeted RFI Drafts & Unresolved Findings ({rfis.length})</h2>
          <span className="badge badge-amber">{unresolvedEvals.length} Unresolved Link(s)</span>
        </div>

        {rfis.length === 0 ? (
          <div>No unresolved findings or RFIs generated for this project.</div>
        ) : (
          <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
            {rfis.map((rfi) => {
              const dec = getDecision(rfi.rfi_id);
              const linkedEval = unresolvedEvals.find((e) => e.po_id === rfi.affected_record_id);
              return (
                <div key={rfi.rfi_id} className="panel" style={{ background: "#faf9f6", padding: 12 }}>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 10 }}>
                    <div>
                      <span className="mono" style={{ fontWeight: 700 }}>{rfi.rfi_id}</span> ·{" "}
                      <strong>{rfi.subject}</strong>
                    </div>
                    <span className={`badge ${dec === "PENDING" ? "badge-amber" : "badge-green"}`}>{dec}</span>
                  </div>

                  <div style={{ marginTop: 8, fontSize: 12.5 }}>
                    <div>
                      <strong>Question:</strong> {rfi.question}
                    </div>
                    <div>
                      <strong>Required Evidence:</strong> {rfi.required_evidence}
                    </div>
                    <div>
                      <strong>Operational Consequence:</strong> {rfi.operational_consequence}
                    </div>
                    <div className="mono" style={{ fontSize: 11.5, color: "var(--ink-secondary)", marginTop: 4 }}>
                      Responsible Party: {rfi.responsible_party ?? "Unassigned"} · Missing Param:{" "}
                      {rfi.missing_parameter}
                    </div>
                  </div>

                  <div style={{ display: "flex", gap: 8, marginTop: 10, alignItems: "center", flexWrap: "wrap" }}>
                    <input
                      className="text-input"
                      placeholder="Reviewer notes..."
                      value={notesMap[rfi.rfi_id] ?? ""}
                      onChange={(e) => setNotesMap((m) => ({ ...m, [rfi.rfi_id]: e.target.value }))}
                      style={{ flex: 1, minWidth: 200 }}
                    />
                    <button
                      className="btn"
                      onClick={() => handleDecision(rfi.rfi_id, "RFI", "ACKNOWLEDGED")}
                    >
                      Acknowledge
                    </button>
                    <button
                      className="btn btn-primary"
                      onClick={() => handleDecision(rfi.rfi_id, "RFI", "RFI_SENT_AUTHORIZED")}
                    >
                      Authorize RFI Dispatch
                    </button>
                    {linkedEval && (
                      <button
                        className="btn"
                        onClick={() => onInspectEvidence(`${rfi.rfi_id} Evidence`, linkedEval.finding.evidence)}
                      >
                        Inspect Evidence
                      </button>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
};

export const AgentConsoleView: React.FC<{ job: JobRecord }> = ({ job }) => {
  const deltaMeta = job.delta_result?.execution_metadata ?? {};
  const impactMeta = job.impact_result?.execution_metadata ?? {};
  const recMeta = job.recovery_result?.execution_metadata ?? {};
  const [mcpInfo, setMcpInfo] = useState<{
    server_name: string;
    simulated_amber_client: string;
    tool_count: number;
    tools: Array<{ name: string; description: string }>;
  } | null>(null);

  useEffect(() => {
    fetchMcpTools().then(setMcpInfo).catch(() => {});
  }, []);

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
      <div className="panel">
        <div className="panel-header">
          <div>
            <h2 className="panel-title">Specialist Agent & MCP Execution Console</h2>
            <div style={{ fontSize: 12, color: "var(--ink-secondary)" }}>
              Job ID: <span className="mono">{job.job_id}</span> · Idempotency Key:{" "}
              <span className="mono">{job.idempotency_key.slice(0, 16)}...</span>
            </div>
          </div>
          <span className="badge badge-green">MCP Server: specripple-procurement-intelligence</span>
        </div>

        <table className="data-table">
          <thead>
            <tr>
              <th>Stage</th>
              <th>Status</th>
              <th>Checkpoint Message</th>
              <th>Completed At</th>
            </tr>
          </thead>
          <tbody>
            {job.stages.map((s) => (
              <tr key={s.stage}>
                <td className="mono" style={{ fontWeight: 700 }}>{s.stage.toUpperCase()}</td>
                <td>
                  <span className={`badge ${s.status === "COMPLETED" ? "badge-green" : "badge-amber"}`}>
                    {s.status}
                  </span>
                </td>
                <td>{s.message}</td>
                <td className="mono">{s.completed_at ?? "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="kpi-grid">
        <div className="kpi-card">
          <div className="kpi-label">Delta Intelligence</div>
          <div className="kpi-value">{String(deltaMeta.latency_ms ?? "—")} ms</div>
          <div className="kpi-sub">Model: {String(deltaMeta.model ?? "offline_hybrid")}</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Impact Intelligence</div>
          <div className="kpi-value">{String(impactMeta.latency_ms ?? "—")} ms</div>
          <div className="kpi-sub">Evidence Gate: {String(impactMeta.evidence_gating_enabled ?? true)}</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Recovery Intelligence</div>
          <div className="kpi-value">{String(recMeta.latency_ms ?? "—")} ms</div>
          <div className="kpi-sub">Solver: {job.recovery_result?.solver_name ?? "OR-Tools_CP-SAT"}</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">External API Cost</div>
          <div className="kpi-value">$0.00</div>
          <div className="kpi-sub">Offline-first deterministic + local NLP</div>
        </div>
      </div>

      <div className="panel">
        <div className="panel-header">
          <h2 className="panel-title">
            Amber Orchestrator Simulator & Live MCP Tool Inventory ({mcpInfo?.tool_count ?? 9} Tools)
          </h2>
          <span className="badge badge-blue">Local Simulation (Not Kaya Production)</span>
        </div>
        <div style={{ fontSize: 12.5, marginBottom: 10 }}>
          Kaya's Amber agent connects locally via stdio MCP (
          <span className="mono">python scripts/amber_simulator.py {job.project_id}</span>), discovering live
          registered tools directly from <span className="mono">specripple.mcp_server</span>.
        </div>
        {mcpInfo && mcpInfo.tools.length > 0 && (
          <table className="data-table" style={{ marginBottom: 12 }}>
            <thead>
              <tr>
                <th>MCP Tool Name</th>
                <th>Description</th>
              </tr>
            </thead>
            <tbody>
              {mcpInfo.tools.map((t) => (
                <tr key={t.name}>
                  <td className="mono" style={{ fontWeight: 700 }}>{t.name}</td>
                  <td>{t.description}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        <pre className="quote-box" style={{ maxHeight: 210, overflowY: "auto" }}>
          {JSON.stringify(
            {
              mcp_server: mcpInfo?.server_name ?? "specripple-procurement-intelligence",
              registered_mcp_tools: mcpInfo ? mcpInfo.tools.map((t) => t.name) : [],
              delta_summary: job.delta_result?.summary,
              impact_summary: job.impact_result?.summary,
              recovery_status: job.recovery_result?.status,
              readiness_status: job.recovery_result?.readiness_status,
            },
            null,
            2
          )}
        </pre>
      </div>
    </div>
  );
};

export const BenchmarkLabView: React.FC = () => {
  const [data, setData] = useState<{ evaluated: boolean; results?: Record<string, unknown>; message?: string } | null>(
    null
  );

  useEffect(() => {
    fetchBenchmarks().then(setData);
  }, []);

  if (!data) {
    return <div className="panel">Loading evaluation results...</div>;
  }

  if (!data.evaluated || !data.results) {
    return (
      <div className="panel">
        <div className="panel-header">
          <h2 className="panel-title">Benchmark Laboratory</h2>
          <span className="badge badge-amber">Not evaluated</span>
        </div>
        <p>{data.message ?? "Not evaluated yet. Run `python scripts/run_evaluation.py` to generate RESULTS.json."}</p>
      </div>
    );
  }

  const res = data.results as Record<string, any>;
  const testA = res.test_a_metrics ?? {};
  const testB = res.test_b_metrics ?? {};
  const testBV2 = res.test_b_v2_metrics ?? {};
  const freshMetrics = res.fresh_seed_metrics ?? {};
  const commCal = res.commitment_calibration ?? {};
  const baselines = (res.baselines ?? []) as Array<Record<string, any>>;
  const ablations = (res.ablations ?? []) as Array<Record<string, any>>;
  const calBins = (res.commitment_calibration?.bins ?? res.calibration?.bins ?? []) as Array<Record<string, any>>;
  const scale = res.scale_test ?? {};
  const scaleCurve = (res.scale_curve ?? []) as Array<Record<string, any>>;
  const optSolvers = (res.optimization_challenge?.solvers ?? []) as Array<Record<string, any>>;
  const mixedSolvers = (res.mixed_optimization_suite?.solvers ?? []) as Array<Record<string, any>>;
  const adv = res.adversarial_suite ?? {};

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
      <div className="callout-banner">
        <strong>Synthetic Benchmark Disclosure:</strong> Measured outputs loaded directly from{" "}
        <span className="mono">results/RESULTS.json</span> (Timestamp: {String(res.timestamp ?? "")}).
        All benchmark scenarios are synthetic and isolated from runtime inputs.
      </div>

      <div className="kpi-grid">
        <div className="kpi-card">
          <div className="kpi-label">Test A Change F1</div>
          <div className="kpi-value">{((testA.material_change_f1 ?? 0) * 100).toFixed(1)}%</div>
          <div className="kpi-sub">Held-out unseen templates (n={testA.n_scenarios ?? 0})</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Final Frozen Acc (n={freshMetrics.n_scenarios ?? 0})</div>
          <div className="kpi-value tabular">{((freshMetrics.three_state_accuracy ?? testA.three_state_accuracy ?? 0) * 100).toFixed(1)}%</div>
          <div className="kpi-sub">
            Test A Regression: {((testA.three_state_accuracy ?? 0) * 100).toFixed(1)}% · FCR:{" "}
            {((freshMetrics.false_compliance_rate ?? 0) * 100).toFixed(1)}%
          </div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Evidence Verbatim Rate</div>
          <div className="kpi-value tabular">{((testA.evidence_verbatim_rate ?? 0) * 100).toFixed(1)}%</div>
          <div className="kpi-sub">
            Test B Orig: {((testB.three_state_accuracy ?? 0) * 100).toFixed(1)}% · Untouched v2:{" "}
            {((testBV2.three_state_accuracy ?? 0) * 100).toFixed(1)}%
          </div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">520-PO Scale Latency</div>
          <div className="kpi-value tabular">{scale.end_to_end_ms ? `${Number(scale.end_to_end_ms).toFixed(0)} ms` : "N/A"}</div>
          <div className="kpi-sub">
            Warm: {scale.warm_end_to_end_ms ? `${Number(scale.warm_end_to_end_ms).toFixed(0)} ms` : "N/A"} · Comm. ECE:{" "}
            {commCal.ece ?? res.calibration?.ece ?? "N/A"}
          </div>
        </div>
      </div>

      {mixedSolvers.length > 0 && (
        <div className="panel">
          <div className="panel-header">
            <h2 className="panel-title">
              Mixed Portfolio Optimization Suite (n={res.mixed_optimization_suite?.n_cases ?? 0}: Simple, Coupled, Infeasible)
            </h2>
          </div>
          <table className="data-table">
            <thead>
              <tr>
                <th>Solver</th>
                <th>Feasible Subset Acc</th>
                <th>Infeasible Rejection</th>
                <th>Opt. Gap (Feasible Only)</th>
                <th>Runtime (ms)</th>
              </tr>
            </thead>
            <tbody>
              {mixedSolvers.map((s) => (
                <tr key={s.name}>
                  <td className="mono"><strong>{s.name}</strong></td>
                  <td className="mono tabular">{(s.feasible_subset_feasibility_rate * 100).toFixed(1)}%</td>
                  <td className="mono tabular">{(s.infeasible_detection_rate * 100).toFixed(1)}%</td>
                  <td className="mono tabular">
                    {s.mean_opt_gap_on_feasible_pct !== null ? `${s.mean_opt_gap_on_feasible_pct.toFixed(2)}%` : "N/A"}
                  </td>
                  <td className="mono tabular">{s.mean_runtime_ms} ms</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {optSolvers.length > 0 && (
        <div className="panel">
          <div className="panel-header">
            <h2 className="panel-title">
              Multi-PO Contention Stress Test (n={res.optimization_challenge?.n_cases ?? 0}, Adversarial:{" "}
              {adv.passed ?? 0}/{adv.total_fixtures ?? 0})
            </h2>
          </div>
          <table className="data-table">
            <thead>
              <tr>
                <th>Solver</th>
                <th>Feasibility Rate</th>
                <th>Constraint Violation Rate</th>
                <th>Mean Total Impact</th>
                <th>Mean Opt. Gap (%)</th>
                <th>Runtime (ms)</th>
              </tr>
            </thead>
            <tbody>
              {optSolvers.map((s) => (
                <tr key={s.name}>
                  <td className="mono"><strong>{s.name}</strong></td>
                  <td className="mono">{(s.feasibility_rate * 100).toFixed(1)}%</td>
                  <td className="mono">{(s.constraint_violation_rate * 100).toFixed(1)}%</td>
                  <td className="mono">
                    {s.mean_total_impact_cents !== null
                      ? `$${Math.round(s.mean_total_impact_cents / 100).toLocaleString("en-US")}`
                      : "N/A"}
                  </td>
                  <td className="mono">
                    {s.mean_optimality_gap_pct !== null ? `${s.mean_optimality_gap_pct.toFixed(2)}%` : "N/A"}
                  </td>
                  <td className="mono">{s.mean_runtime_ms} ms</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {scaleCurve.length > 0 && (
        <div className="panel">
          <div className="panel-header">
            <h2 className="panel-title">Scalability Benchmark (50 to 1,000 Commitments — Cold vs. Warm Snapshot Cache)</h2>
          </div>
          <table className="data-table">
            <thead>
              <tr>
                <th>Commitments</th>
                <th>Cold Total (ms)</th>
                <th>Warm Total (ms)</th>
                <th>Impact+Verify (Cold)</th>
                <th>CP-SAT (ms)</th>
                <th>Peak Memory</th>
              </tr>
            </thead>
            <tbody>
              {scaleCurve.map((c) => (
                <tr key={c.num_commitments}>
                  <td className="mono"><strong>{c.num_commitments}</strong></td>
                  <td className="mono">{c.cold_ms?.total} ms</td>
                  <td className="mono">{c.warm_ms?.total} ms</td>
                  <td className="mono">{c.cold_ms?.impact} ms</td>
                  <td className="mono">{c.cold_ms?.recovery} ms</td>
                  <td className="mono">{c.peak_memory_mb} MB</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <div className="two-col">
        <div className="panel">
          <div className="panel-header">
            <h2 className="panel-title">Baselines Comparison (Test A Held-Out)</h2>
          </div>
          <div style={{ height: 240 }}>
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={baselines.filter((b) => b.three_state_accuracy !== null)}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e0d8" />
                <XAxis dataKey="name" tick={{ fontSize: 10 }} />
                <YAxis domain={[0, 1]} tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="three_state_accuracy" name="3-State Acc" fill="#34566a" isAnimationActive={false} />
                <Bar dataKey="false_alarm_rate" name="False Alarm Rate" fill="#b5473d" isAnimationActive={false} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="panel">
          <div className="panel-header">
            <h2 className="panel-title">Confidence Reliability Diagram</h2>
          </div>
          <div style={{ height: 240 }}>
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={calBins}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e0d8" />
                <XAxis dataKey="mean_confidence" tick={{ fontSize: 11 }} />
                <YAxis domain={[0, 1]} tick={{ fontSize: 11 }} />
                <Tooltip />
                <Line
                  type="monotone"
                  dataKey="empirical_accuracy"
                  name="Empirical Acc"
                  stroke="#28745b"
                  strokeWidth={2}
                  isAnimationActive={false}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      <div className="panel">
        <div className="panel-header">
          <h2 className="panel-title">Ablation Studies</h2>
        </div>
        <table className="data-table">
          <thead>
            <tr>
              <th>Configuration</th>
              <th>Change F1</th>
              <th>3-State Accuracy</th>
              <th>False Alarm Rate</th>
              <th>Opt. Gap (%)</th>
            </tr>
          </thead>
          <tbody>
            {ablations.map((a, idx) => (
              <tr key={idx}>
                <td><strong>{a.name}</strong></td>
                <td className="mono">
                  {a.material_change_f1 !== undefined ? `${(a.material_change_f1 * 100).toFixed(1)}%` : "—"}
                </td>
                <td className="mono">
                  {a.three_state_accuracy !== undefined ? `${(a.three_state_accuracy * 100).toFixed(1)}%` : "—"}
                </td>
                <td className="mono">
                  {a.false_alarm_rate !== undefined ? `${(a.false_alarm_rate * 100).toFixed(1)}%` : "—"}
                </td>
                <td className="mono">{a.recovery_optimality_gap_pct !== undefined ? `${a.recovery_optimality_gap_pct}%` : "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
};

export const ByodUploadView: React.FC<{ onProjectCreated: (projectId: string) => void }> = ({
  onProjectCreated,
}) => {
  const [name, setName] = useState("Custom Substation Revision");
  const [budgetUsd, setBudgetUsd] = useState(350000);
  const [delayCostUsd, setDelayCostUsd] = useState(25000);
  const [files, setFiles] = useState<FileList | null>(null);
  const [status, setStatus] = useState<string>("");
  const [warnings, setWarnings] = useState<string[]>([]);
  const [uploading, setUploading] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!files || files.length === 0) {
      setStatus("Please select at least an original and revised specification file (.pdf, .docx, or .txt).");
      return;
    }
    setUploading(true);
    setStatus("");
    try {
      const fd = new FormData();
      fd.append("project_name", name);
      fd.append("budget_cap_cents", String(Math.round(budgetUsd * 100)));
      fd.append("daily_delay_cost_cents", String(Math.round(delayCostUsd * 100)));
      Array.from(files).forEach((f) => fd.append("files", f));
      const res = await uploadByodProject(fd);
      setWarnings(res.missing_warnings);
      setStatus(`Uploaded and analyzed project '${res.project_id}' successfully.`);
      onProjectCreated(res.project_id);
    } catch (err) {
      setStatus(String(err));
    } finally {
      setUploading(false);
    }
  };

  return (
    <div className="two-col">
      <div className="panel">
        <div className="panel-header">
          <h2 className="panel-title">Bring Your Own Documents (BYOD)</h2>
        </div>
        <form onSubmit={handleSubmit} style={{ display: "flex", flexDirection: "column", gap: 12 }}>
          <label>
            <div style={{ fontWeight: 600, marginBottom: 4 }}>Project Name</div>
            <input className="text-input" style={{ width: "100%" }} value={name} onChange={(e) => setName(e.target.value)} />
          </label>
          <div className="two-col">
            <label>
              <div style={{ fontWeight: 600, marginBottom: 4 }}>Budget Cap (USD)</div>
              <input
                type="number"
                className="text-input"
                style={{ width: "100%" }}
                value={budgetUsd}
                onChange={(e) => setBudgetUsd(Number(e.target.value))}
              />
            </label>
            <label>
              <div style={{ fontWeight: 600, marginBottom: 4 }}>Daily Delay Cost (USD)</div>
              <input
                type="number"
                className="text-input"
                style={{ width: "100%" }}
                value={delayCostUsd}
                onChange={(e) => setDelayCostUsd(Number(e.target.value))}
              />
            </label>
          </div>
          <label>
            <div style={{ fontWeight: 600, marginBottom: 4 }}>
              Select Documents (.pdf, .docx, .txt, .csv, .json)
            </div>
            <input type="file" multiple accept=".pdf,.docx,.txt,.md,.csv,.json" onChange={(e) => setFiles(e.target.files)} />
          </label>
          <button type="submit" className="btn btn-primary" disabled={uploading}>
            {uploading ? "Uploading & Running ECMR..." : "Upload & Run Assessment"}
          </button>
          {status && <div className="callout-banner">{status}</div>}
          {warnings.length > 0 && (
            <div className="callout-banner callout-hypothetical">
              {warnings.map((w, i) => (
                <div key={i}>{w}</div>
              ))}
            </div>
          )}
        </form>
      </div>

      <div className="panel">
        <div className="panel-header">
          <h2 className="panel-title">Input Format Guidance & CSV Templates</h2>
        </div>
        <p style={{ marginTop: 0 }}>
          Supported formats: <strong>Digital PDF</strong>, <strong>DOCX</strong>, <strong>TXT/MD</strong>,{" "}
          <strong>CSV</strong>, and <strong>JSON</strong>. Scanned image-only PDFs (raster OCR) and CAD drawings are
          not currently parsed and will conservatively produce unresolved findings. Name specification files with{" "}
          <span className="mono">rev1</span> / <span className="mono">rev2</span> /{" "}
          <span className="mono">addendum</span> / <span className="mono">datasheets</span> for automatic role
          detection. Absent procurement records are never fabricated.
        </p>
        <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
          <a className="btn" href="/api/templates/purchase_orders.csv" download>
            Download purchase_orders.csv template
          </a>
          <a className="btn" href="/api/templates/schedule.csv" download>
            Download schedule.csv template
          </a>
          <a className="btn" href="/api/templates/recovery_catalog.csv" download>
            Download recovery_catalog.csv template
          </a>
        </div>
      </div>
    </div>
  );
};
