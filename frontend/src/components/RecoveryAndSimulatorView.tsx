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
  const defaultRec =
    recovery.pareto_frontier.find((p) => p.is_recommended) ?? recovery.pareto_frontier[0] ?? null;
  const [focusedPlanId, setFocusedPlanId] = useState<string>(defaultRec?.plan_id ?? "");

  const focusedPlan =
    recovery.pareto_frontier.find((p) => p.plan_id === focusedPlanId) ?? defaultRec;

  const frontierData = recovery.pareto_frontier.map((p) => ({
    plan_id: p.plan_id,
    delay_days: p.delay_days,
    cost_usd: (p.direct_cost_cents + p.disruption_cost_cents) / 100,
    total_impact_usd: p.total_impact_cents / 100,
    recommended: p.is_recommended,
  }));

  const directDisruptCents = focusedPlan
    ? focusedPlan.direct_cost_cents + focusedPlan.disruption_cost_cents
    : 0;
  const delayPenaltyCents = focusedPlan
    ? Math.max(0, focusedPlan.total_impact_cents - directDisruptCents)
    : 0;

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
      <div className="editorial-header">
        <div style={{ flex: "1 1 420px", minWidth: 0 }}>
          <div className="editorial-eyebrow">Constrained Multi-Objective Optimization</div>
          <h2 className="editorial-title">Cost vs. Delay Pareto Frontier (OR-Tools CP-SAT)</h2>
          <p className="editorial-sub">
            Solver: <span className="mono">{recovery.solver_name}</span> · Status:{" "}
            <span className="mono">{recovery.status}</span> · Readiness:{" "}
            <span className="mono">{recovery.readiness_status ?? recovery.status}</span> · Optimal:{" "}
            <span className="mono">{recovery.optimality_proven ? "PROVEN" : "FEASIBLE"}</span> · Runtime:{" "}
            <span className="mono">{recovery.solver_runtime_ms} ms</span>
          </p>
        </div>
        <div style={{ display: "flex", gap: 8, alignItems: "center", flexShrink: 0 }}>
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
        <div className="decision-briefing">
          <div className="decision-kicker">CONDITIONAL / PARTIAL RECOVERY READINESS</div>
          <div className="decision-headline">
            Conditional / Partial Recovery Readiness: Resolves confirmed violations pending{" "}
            {recovery.unresolved_blockers.length} open RFI(s).
          </div>
          <div className="decision-detail">
            These Pareto plans resolve verified violations, while {recovery.unresolved_blockers.length}{" "}
            unresolved requirement(s) await supplier RFI certification. Full project readiness remains
            conditional on closing open RFIs.
          </div>
        </div>
      )}

      {recovery.infeasibility_reasons.length > 0 && (
        <div className="callout-banner" style={{ borderLeftColor: "var(--status-red)", background: "var(--status-red-bg)" }}>
          <strong>Infeasible Recovery Instance:</strong> {recovery.infeasibility_reasons.join(" ")}
        </div>
      )}

      {focusedPlan && (
        <div className="metric-strip">
          <div className="metric-cell">
            <div className="metric-label">Focused Plan ({focusedPlan.is_recommended ? "Recommended" : "Alternative"})</div>
            <div className="metric-value mono" style={{ fontSize: 22, color: focusedPlan.is_recommended ? "var(--copper)" : "var(--deep-ink)" }}>
              {focusedPlan.plan_id}
            </div>
            <div className="metric-sub">Completion Day {focusedPlan.project_completion_day}</div>
          </div>
          <div className="metric-cell">
            <div className="metric-label">Direct + Disruption Cost</div>
            <div className="metric-value tabular">{fmtUsd(directDisruptCents)}</div>
            <div className="metric-sub">Procurement + expedited switches</div>
          </div>
          <div className="metric-cell">
            <div className="metric-label">Schedule Extension</div>
            <div className="metric-value tabular">+{focusedPlan.delay_days}d</div>
            <div className="metric-sub">Penalty accrual: {fmtUsd(delayPenaltyCents)}</div>
          </div>
          <div className="metric-cell">
            <div className="metric-label">Total Modelled Impact</div>
            <div className="metric-value tabular" style={{ color: "var(--deep-ink)" }}>
              {fmtUsd(focusedPlan.total_impact_cents)}
            </div>
            <div className="metric-sub">Direct + Disruption + Delay Penalty</div>
          </div>
        </div>
      )}

      <div className="panel">
        <div className="panel-header">
          <div>
            <h3 className="panel-title">Non-Dominated Pareto Frontier &amp; Recovery Actions</h3>
            <div style={{ fontSize: 12, color: "var(--ink-muted)", marginTop: 2 }}>
              <strong>Financial Basis:</strong>{" "}
              <span className="mono tabular">
                Total Modelled Impact = (Direct + Disruption Cost) + (Delay Days × Daily Delay Penalty)
              </span>
              . Cheaper direct recovery options often incur higher delay penalties—click any plan row to compare total
              project cost above.
            </div>
          </div>
          <div style={{ display: "flex", gap: 14, fontSize: 12 }}>
            <span className="status-inline">
              <span className="status-dot" style={{ background: "#B87543" }} />
              Recommended Plan
            </span>
            <span className="status-inline">
              <span className="status-dot" style={{ background: "#29443C" }} />
              Alternative Pareto Plan
            </span>
          </div>
        </div>

        {recovery.pareto_frontier.length > 0 && (
          <div className="two-col" style={{ gridTemplateColumns: "0.92fr 1.28fr", alignItems: "start" }}>
            <div style={{ height: 250 }}>
              <ResponsiveContainer width="100%" height="100%">
                <ScatterChart margin={{ top: 14, right: 18, bottom: 26, left: 28 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#DFD9CE" />
                  <XAxis
                    type="number"
                    dataKey="delay_days"
                    name="Project Delay"
                    unit="d"
                    tick={{ fontSize: 11, fill: "#343C39" }}
                    label={{ value: "Project Delay (Days)", position: "insideBottom", offset: -10, fontSize: 11, fill: "#343C39" }}
                  />
                  <YAxis
                    type="number"
                    dataKey="cost_usd"
                    name="Direct + Disruption Cost"
                    tick={{ fontSize: 11, fill: "#343C39" }}
                    tickFormatter={(v) => `$${Math.round(Number(v) / 1000)}k`}
                    label={{
                      value: "Direct Cost ($k USD)",
                      angle: -90,
                      position: "insideLeft",
                      dx: -12,
                      style: { textAnchor: "middle", fill: "#343C39" },
                      fontSize: 11,
                    }}
                  />
                  <Tooltip
                    content={({ active, payload }) => {
                      if (!active || !payload?.length) return null;
                      const pt = payload[0].payload as Record<string, unknown>;
                      return (
                        <div className="panel" style={{ padding: "8px 10px", fontSize: 12 }}>
                          <div className="mono" style={{ fontWeight: 700, color: pt.recommended ? "#B87543" : "#182724" }}>
                            {String(pt.plan_id)} {pt.recommended ? "[RECOMMENDED]" : ""}
                          </div>
                          <div>Direct Cost: ${Number(pt.cost_usd).toLocaleString()}</div>
                          <div>Delay: +{String(pt.delay_days)} days</div>
                          <div>Total Impact: ${Number(pt.total_impact_usd).toLocaleString()}</div>
                        </div>
                      );
                    }}
                  />
                  <Scatter
                    name="Alternative Pareto Plans"
                    data={frontierData.filter((d) => !d.recommended)}
                    fill="#29443C"
                    isAnimationActive={false}
                  />
                  <Scatter
                    name="Recommended Plan"
                    data={frontierData.filter((d) => d.recommended)}
                    fill="#B87543"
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
                  {recovery.pareto_frontier.map((p: RecoveryPlan) => {
                    const isFocused = focusedPlan?.plan_id === p.plan_id;
                    return (
                      <tr
                        key={p.plan_id}
                        className={isFocused ? "row-selected" : undefined}
                        style={{ cursor: "pointer" }}
                        onClick={() => setFocusedPlanId(p.plan_id)}
                      >
                        <td className="mono tabular">
                          <strong>{p.plan_id}</strong>{" "}
                          {p.is_recommended && <span className="badge badge-copper">RECOMMENDED</span>}
                        </td>
                        <td>
                          <div>{p.selected_action_titles.join(" + ")}</div>
                          <button
                            className="btn"
                            style={{ height: 22, fontSize: 11, marginTop: 4, padding: "0 8px" }}
                            onClick={(e) => {
                              e.stopPropagation();
                              onInspectEvidence(`${p.plan_id} Supporting Evidence`, p.supporting_evidence);
                            }}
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
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>

      <div className="panel">
        <div className="panel-header">
          <h3 className="panel-title">Rejected Recovery Options &amp; Constraint Justifications</h3>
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
                  <td style={{ fontWeight: 600 }}>{r.title}</td>
                  <td className="mono tabular">{fmtUsd(r.direct_cost_cents)}</td>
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
    <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
      <div className="editorial-header">
        <div>
          <div className="editorial-eyebrow">What-If Sandbox</div>
          <h2 className="editorial-title">Hypothetical Counterfactual Simulator</h2>
          <p className="editorial-sub">
            Modifying constraints below invokes the live OR-Tools CP-SAT optimizer in isolation without mutating
            actual purchase orders or project records.
          </p>
        </div>
        <span className={`badge ${simResult ? "badge-copper" : "badge-green"}`}>
          {simResult ? "HYPOTHETICAL SCENARIO" : "DOCUMENTED BASELINE"}
        </span>
      </div>

      <div className="two-col">
        <div className="panel">
          <div className="panel-header">
            <h3 className="panel-title">Scenario Controls</h3>
          </div>
          <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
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
                style={{ width: "100%", accentColor: "#B87543" }}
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
                style={{ width: "100%", accentColor: "#B87543" }}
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
                <label key={opt.action_id} style={{ display: "flex", gap: 8, alignItems: "center", marginBottom: 5 }}>
                  <input
                    type="checkbox"
                    checked={disabledIds.includes(opt.action_id)}
                    onChange={() => toggleDisable(opt.action_id)}
                    style={{ accentColor: "#B87543" }}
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
                style={{ accentColor: "#B87543" }}
              />
              <span>Hypothetically assume Engineer-of-Record grants waiver approval</span>
            </label>

            <button className="btn btn-copper" onClick={runSim} disabled={running}>
              {running ? "Optimizing..." : "Re-Run Recovery Optimizer"}
            </button>
          </div>
        </div>

        <div className="panel">
          <div className="panel-header">
            <h3 className="panel-title">Simulated vs. Baseline Comparison</h3>
          </div>

          <table className="data-table">
            <thead>
              <tr>
                <th>Scenario</th>
                <th>Status</th>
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
              <tr className="row-selected">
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
                <td className="mono tabular">{recPlan ? fmtUsd(recPlan.total_impact_cents) : "N/A"}</td>
              </tr>
            </tbody>
          </table>

          {active.infeasibility_reasons.length > 0 && (
            <div className="callout-banner" style={{ marginTop: 12, borderLeftColor: "var(--status-red)", background: "var(--status-red-bg)" }}>
              {active.infeasibility_reasons.join(" ")}
            </div>
          )}

          {recPlan && (
            <div style={{ marginTop: 14 }}>
              <div style={{ fontWeight: 700, marginBottom: 6 }}>Active Plan Actions:</div>
              <ul style={{ margin: 0, paddingLeft: 18, color: "var(--graphite)" }}>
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
