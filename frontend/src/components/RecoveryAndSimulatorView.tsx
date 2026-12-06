import React, { useState } from "react";
import {
  CartesianGrid,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { simulateRecovery } from "../api";
import type { EvidenceItem, ProjectBundleData, RecoveryOutput, RecoveryPlan } from "../types";

interface RecoveryViewProps {
  recovery: RecoveryOutput;
  onInspectEvidence: (title: string, evidence: EvidenceItem[]) => void;
}

const fmtUsd = (cents: number) =>
  `$${(cents / 100).toLocaleString("en-US", { minimumFractionDigits: 0, maximumFractionDigits: 0 })}`;

export const RecoveryIntelligenceView: React.FC<RecoveryViewProps> = ({ recovery, onInspectEvidence }) => {
  const frontierData = recovery.pareto_frontier.map((p) => ({
    plan_id: p.plan_id,
    delay_days: p.delay_days,
    cost_usd: (p.direct_cost_cents + p.disruption_cost_cents) / 100,
    total_impact_usd: p.total_impact_cents / 100,
    recommended: p.is_recommended,
  }));

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
      <div className="panel">
        <div className="panel-header">
          <div>
            <h2 className="panel-title">Cost vs. Delay Pareto Frontier (OR-Tools CP-SAT)</h2>
            <div style={{ fontSize: 12, color: "var(--ink-secondary)" }}>
              Solver: <span className="mono">{recovery.solver_name}</span> · Status:{" "}
              <span className="mono">{recovery.status}</span> · Readiness:{" "}
              <span className="mono">{recovery.readiness_status ?? recovery.status}</span> · Optimal:{" "}
              <span className="mono">{recovery.optimality_proven ? "PROVEN" : "FEASIBLE"}</span> · Runtime:{" "}
              <span className="mono">{recovery.solver_runtime_ms} ms</span>
            </div>
          </div>
          <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
            <span className={`badge ${recovery.status === "OPTIMAL" ? "badge-green" : "badge-amber"}`}>
              {recovery.pareto_frontier.length} Non-Dominated Plan(s)
            </span>
            <a
              className="btn"
              href={`/api/projects/${encodeURIComponent(recovery.project_id)}/certificate.pdf`}
              download
            >
              Export Decision Certificate (PDF)
            </a>
          </div>
        </div>

        {recovery.partial_recovery && (
          <div className="callout-banner callout-hypothetical" style={{ marginBottom: 12 }}>
            <strong>Conditional / Partial Recovery Readiness:</strong> These plans resolve confirmed violations, while{" "}
            {recovery.unresolved_blockers.length} unresolved requirement(s) still await RFI certification. Full project
            readiness is conditional on resolving open RFIs.
          </div>
        )}

        {recovery.infeasibility_reasons.length > 0 && (
          <div className="callout-banner" style={{ borderLeftColor: "var(--status-red)", background: "var(--status-red-bg)" }}>
            <strong>Infeasible Recovery Instance:</strong> {recovery.infeasibility_reasons.join(" ")}
          </div>
        )}

        {recovery.pareto_frontier.length > 0 && (
          <div style={{ fontSize: 12, color: "var(--ink-secondary)", marginBottom: 10 }}>
            <strong>Financial Basis:</strong>{" "}
            <span className="mono tabular">
              Total Modelled Impact = (Direct + Disruption Cost) + (Delay Days × Daily Delay Penalty)
            </span>
            . Pareto plans minimize direct expenditure against schedule extension; delay penalties are additive.
          </div>
        )}

        {recovery.pareto_frontier.length > 0 && (
          <div className="two-col" style={{ alignItems: "center" }}>
            <div style={{ height: 240 }}>
              <ResponsiveContainer width="100%" height="100%">
                <ScatterChart margin={{ top: 14, right: 20, bottom: 20, left: 26 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e0d8" />
                  <XAxis
                    type="number"
                    dataKey="delay_days"
                    name="Project Delay"
                    unit="d"
                    tick={{ fontSize: 11 }}
                    label={{ value: "Project Delay (Days)", position: "insideBottom", offset: -8, fontSize: 11 }}
                  />
                  <YAxis
                    type="number"
                    dataKey="cost_usd"
                    name="Direct + Disruption Cost"
                    tick={{ fontSize: 11 }}
                    tickFormatter={(v) => `$${Math.round(Number(v) / 1000)}k`}
                    label={{
                      value: "Direct Cost ($k USD)",
                      angle: -90,
                      position: "insideLeft",
                      dx: -12,
                      style: { textAnchor: "middle" },
                      fontSize: 11,
                    }}
                  />
                  <Tooltip
                    content={({ active, payload }) => {
                      if (!active || !payload?.length) return null;
                      const pt = payload[0].payload as Record<string, unknown>;
                      return (
                        <div className="panel" style={{ padding: "8px 10px", fontSize: 12 }}>
                          <div className="mono" style={{ fontWeight: 700 }}>
                            {String(pt.plan_id)} {pt.recommended ? "[RECOMMENDED]" : ""}
                          </div>
                          <div>Cost: ${Number(pt.cost_usd).toLocaleString()}</div>
                          <div>Delay: +{String(pt.delay_days)} days</div>
                          <div>Total Impact: ${Number(pt.total_impact_usd).toLocaleString()}</div>
                        </div>
                      );
                    }}
                  />
                  <Scatter
                    name="Alternative Pareto Plans"
                    data={frontierData.filter((d) => !d.recommended)}
                    fill="#34566a"
                    isAnimationActive={false}
                  />
                  <Scatter
                    name="Recommended Plan"
                    data={frontierData.filter((d) => d.recommended)}
                    fill="#28745b"
                    isAnimationActive={false}
                  />
                </ScatterChart>
              </ResponsiveContainer>
            </div>

            <div>
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Plan</th>
                    <th>Actions</th>
                    <th>Direct + Disrupt.</th>
                    <th>Delay</th>
                    <th>Total Impact</th>
                    <th>Checks</th>
                  </tr>
                </thead>
                <tbody>
                  {recovery.pareto_frontier.map((p: RecoveryPlan) => (
                    <tr key={p.plan_id} style={{ background: p.is_recommended ? "#f2f8f5" : undefined }}>
                      <td className="mono tabular">
                        <strong>{p.plan_id}</strong>{" "}
                        {p.is_recommended && <span className="badge badge-green">RECOMMENDED</span>}
                      </td>
                      <td>
                        <div>{p.selected_action_titles.join(" + ")}</div>
                        <button
                          className="btn"
                          style={{ height: 22, fontSize: 11, marginTop: 4 }}
                          onClick={() => onInspectEvidence(`${p.plan_id} Supporting Evidence`, p.supporting_evidence)}
                        >
                          Evidence ({p.supporting_evidence.length})
                        </button>
                      </td>
                      <td className="mono tabular">{fmtUsd(p.direct_cost_cents + p.disruption_cost_cents)}</td>
                      <td className="mono tabular">
                        +{p.delay_days}d (D{p.project_completion_day})
                      </td>
                      <td className="mono tabular">
                        <strong>{fmtUsd(p.total_impact_cents)}</strong>
                      </td>
                      <td>
                        <span className="badge badge-green">
                          {Object.values(p.constraint_checks).every(Boolean) ? "ALL PASS" : "CHECK"}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>

      <div className="panel">
        <div className="panel-header">
          <h2 className="panel-title">Rejected Recovery Options & Constraint Justifications</h2>
          <span className="badge badge-red">{recovery.rejected_options.length} Rejected</span>
        </div>
        {recovery.rejected_options.length === 0 ? (
          <div style={{ color: "var(--ink-secondary)" }}>No candidate options were rejected under current constraints.</div>
        ) : (
          <table className="data-table">
            <thead>
              <tr>
                <th>Option ID</th>
                <th>Candidate Action</th>
                <th>Quoted Cost</th>
                <th>Violated Constraints</th>
                <th>Justification</th>
              </tr>
            </thead>
            <tbody>
              {recovery.rejected_options.map((r) => (
                <tr key={r.action_id}>
                  <td className="mono">{r.action_id}</td>
                  <td>{r.title}</td>
                  <td className="mono">{fmtUsd(r.direct_cost_cents)}</td>
                  <td>
                    {r.violated_constraints.map((c) => (
                      <span key={c} className="badge badge-red" style={{ marginRight: 4 }}>
                        {c}
                      </span>
                    ))}
                  </td>
                  <td>{r.rejection_reasons.join(" ")}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
};

interface CounterfactualSimulatorProps {
  bundle: ProjectBundleData;
  baselineRecovery: RecoveryOutput;
}

export const CounterfactualSimulatorView: React.FC<CounterfactualSimulatorProps> = ({
  bundle,
  baselineRecovery,
}) => {
  const [budgetUsd, setBudgetUsd] = useState<number>(Math.round(bundle.budget_cap_cents / 100));
  const [dailyDelayUsd, setDailyDelayUsd] = useState<number>(Math.round(bundle.daily_delay_cost_cents / 100));
  const [disabledIds, setDisabledIds] = useState<string[]>([]);
  const [deadlineDay, setDeadlineDay] = useState<string>("");
  const [approveWaivers, setApproveWaivers] = useState<boolean>(false);
  const [simResult, setSimResult] = useState<RecoveryOutput | null>(null);
  const [running, setRunning] = useState<boolean>(false);

  const toggleDisable = (id: string) => {
    setDisabledIds((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  };

  const runSim = async () => {
    setRunning(true);
    try {
      const waiverIds = approveWaivers
        ? bundle.recovery_options.filter((o) => o.is_safety_critical_waiver).map((o) => o.action_id)
        : [];
      const out = await simulateRecovery(bundle.project_id, {
        project_id: bundle.project_id,
        budget_cap_cents: Math.round(budgetUsd * 100),
        daily_delay_cost_cents: Math.round(dailyDelayUsd * 100),
        disabled_action_ids: disabledIds,
        approved_waiver_action_ids: waiverIds,
        installation_deadline_day: deadlineDay ? Number(deadlineDay) : null,
      });
      setSimResult(out);
    } finally {
      setRunning(false);
    }
  };

  const active = simResult ?? baselineRecovery;
  const recPlan = active.pareto_frontier.find((p) => p.is_recommended) ?? active.pareto_frontier[0];

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
      <div className="callout-banner callout-hypothetical">
        <strong>Hypothetical Counterfactual Simulator:</strong> Modifying parameters below invokes the live OR-Tools CP-SAT
        recovery optimizer in isolation without mutating actual purchase orders or project records.
      </div>

      <div className="two-col">
        <div className="panel">
          <div className="panel-header">
            <h2 className="panel-title">Scenario Controls</h2>
          </div>
          <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
            <label>
              <div style={{ fontWeight: 600, marginBottom: 4 }}>
                Procurement Budget Cap (USD): <span className="mono">${budgetUsd.toLocaleString()}</span>
              </div>
              <input
                type="range"
                min={50000}
                max={600000}
                step={5000}
                value={budgetUsd}
                onChange={(e) => setBudgetUsd(Number(e.target.value))}
                style={{ width: "100%" }}
              />
            </label>

            <label>
              <div style={{ fontWeight: 600, marginBottom: 4 }}>
                Daily Project Delay Cost (USD/day): <span className="mono">${dailyDelayUsd.toLocaleString()}</span>
              </div>
              <input
                type="range"
                min={5000}
                max={100000}
                step={2500}
                value={dailyDelayUsd}
                onChange={(e) => setDailyDelayUsd(Number(e.target.value))}
                style={{ width: "100%" }}
              />
            </label>

            <label>
              <div style={{ fontWeight: 600, marginBottom: 4 }}>Hard Installation Deadline (Day, optional):</div>
              <input
                type="number"
                className="text-input"
                placeholder={`Baseline is Day ${bundle.baseline_completion_day}`}
                value={deadlineDay}
                onChange={(e) => setDeadlineDay(e.target.value)}
              />
            </label>

            <div>
              <div style={{ fontWeight: 600, marginBottom: 6 }}>Disable Specific Recovery Options:</div>
              {bundle.recovery_options.map((opt) => (
                <label key={opt.action_id} style={{ display: "flex", gap: 8, alignItems: "center", marginBottom: 4 }}>
                  <input
                    type="checkbox"
                    checked={disabledIds.includes(opt.action_id)}
                    onChange={() => toggleDisable(opt.action_id)}
                  />
                  <span className="mono">{opt.action_id}</span>
                  <span>{opt.title}</span>
                </label>
              ))}
            </div>

            <label style={{ display: "flex", gap: 8, alignItems: "center" }}>
              <input
                type="checkbox"
                checked={approveWaivers}
                onChange={(e) => setApproveWaivers(e.target.checked)}
              />
              <span>Hypothetically assume Engineer-of-Record grants waiver approval</span>
            </label>

            <button className="btn btn-primary" onClick={runSim} disabled={running}>
              {running ? "Optimizing..." : "Re-Run Recovery Optimizer"}
            </button>
          </div>
        </div>

        <div className="panel">
          <div className="panel-header">
            <h2 className="panel-title">Simulated vs. Baseline Comparison</h2>
            <span className={`badge ${simResult ? "badge-amber" : "badge-green"}`}>
              {simResult ? "HYPOTHETICAL SCENARIO" : "DOCUMENTED BASELINE"}
            </span>
          </div>

          <table className="data-table">
            <thead>
              <tr>
                <th>Scenario</th>
                <th>Feasible?</th>
                <th>Completion</th>
                <th>Total Impact</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <td>Original Pre-Revision Baseline</td>
                <td><span className="badge badge-neutral">PRE-REVISION</span></td>
                <td className="mono">Day {active.baseline_completion_day} (0d delay)</td>
                <td className="mono">$0</td>
              </tr>
              <tr>
                <td>No-Intervention Scenario</td>
                <td><span className="badge badge-red">NON-COMPLIANT</span></td>
                <td className="mono">Day {active.no_intervention_completion_day ?? active.baseline_completion_day}</td>
                <td className="mono">Blocked by violation</td>
              </tr>
              <tr>
                <td>
                  <strong>Selected Recovery Plan</strong>
                  {recPlan ? ` (${recPlan.plan_id})` : ""}
                </td>
                <td>
                  <span className={`badge ${active.status === "INFEASIBLE" ? "badge-red" : "badge-green"}`}>
                    {active.status}
                  </span>
                </td>
                <td className="mono">
                  {recPlan ? `Day ${recPlan.project_completion_day} (+${recPlan.delay_days}d)` : "Infeasible"}
                </td>
                <td className="mono">{recPlan ? fmtUsd(recPlan.total_impact_cents) : "N/A"}</td>
              </tr>
            </tbody>
          </table>

          {active.infeasibility_reasons.length > 0 && (
            <div className="callout-banner" style={{ marginTop: 12, borderLeftColor: "var(--status-red)", background: "var(--status-red-bg)" }}>
              {active.infeasibility_reasons.join(" ")}
            </div>
          )}

          {recPlan && (
            <div style={{ marginTop: 12 }}>
              <div style={{ fontWeight: 700, marginBottom: 4 }}>Active Plan Actions:</div>
              <ul style={{ margin: 0, paddingLeft: 18 }}>
                {recPlan.selected_action_titles.map((t, i) => (
                  <li key={i}>{t}</li>
                ))}
              </ul>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
