import React, { useState } from "react";
import type { RecoveryOutput, ScheduleActivityResult } from "../types";

interface ScheduleGanttViewProps {
  recovery: RecoveryOutput;
}

export const ScheduleGanttView: React.FC<ScheduleGanttViewProps> = ({ recovery }) => {
  const [selectedPlanId, setSelectedPlanId] = useState<string>(
    recovery.recommended_plan_id ?? recovery.pareto_frontier[0]?.plan_id ?? ""
  );

  const selectedPlan =
    recovery.pareto_frontier.find((p) => p.plan_id === selectedPlanId) ?? recovery.pareto_frontier[0];
  const baseActs = recovery.baseline_schedule;
  const planActs = selectedPlan?.schedule ?? baseActs;
  const maxDay = Math.max(
    recovery.baseline_completion_day,
    selectedPlan?.project_completion_day ?? recovery.baseline_completion_day,
    ...planActs.map((a) => a.early_finish),
    1
  );

  const planById: Record<string, ScheduleActivityResult> = {};
  for (const a of planActs) {
    planById[a.activity_id] = a;
  }

  return (
    <div className="panel">
      <div className="panel-header">
        <div>
          <h2 className="panel-title">Schedule Intelligence & Critical-Path Comparison</h2>
          <div style={{ fontSize: 12, color: "var(--ink-secondary)" }}>
            CPM Forward/Backward Pass: Baseline Day {recovery.baseline_completion_day} vs Recovery Plan{" "}
            {selectedPlan ? `${selectedPlan.plan_id} (Day ${selectedPlan.project_completion_day})` : "N/A"}
          </div>
        </div>
        {recovery.pareto_frontier.length > 0 && (
          <select
            className="select-input"
            value={selectedPlan?.plan_id ?? ""}
            onChange={(e) => setSelectedPlanId(e.target.value)}
            aria-label="Compare recovery schedule"
          >
            {recovery.pareto_frontier.map((p) => (
              <option key={p.plan_id} value={p.plan_id}>
                {p.plan_id} {p.is_recommended ? "(Recommended)" : ""} — Finish Day {p.project_completion_day} (+{p.delay_days}d)
              </option>
            ))}
          </select>
        )}
      </div>

      <div style={{ display: "flex", gap: 14, fontSize: 11.5, marginBottom: 12, flexWrap: "wrap" }}>
        <span>
          <span style={{ display: "inline-block", width: 12, height: 10, background: "#8fa2ad", marginRight: 5 }} />
          Baseline Schedule
        </span>
        <span>
          <span style={{ display: "inline-block", width: 12, height: 10, background: "#b5473d", marginRight: 5 }} />
          Recovery Critical Path (0d Float)
        </span>
        <span>
          <span style={{ display: "inline-block", width: 12, height: 10, background: "#28745b", marginRight: 5 }} />
          Recovery Non-Critical (Float Available)
        </span>
      </div>

      <table className="data-table">
        <thead>
          <tr>
            <th style={{ width: "26%" }}>Activity</th>
            <th style={{ width: "10%" }}>Float</th>
            <th style={{ width: "16%" }}>Baseline / Plan</th>
            <th style={{ width: "48%" }}>Timeline (Day 0 → Day {maxDay})</th>
          </tr>
        </thead>
        <tbody>
          {baseActs.map((b) => {
            const p = planById[b.activity_id] ?? b;
            const bLeft = (b.early_start / maxDay) * 100;
            const bWidth = Math.max(((b.early_finish - b.early_start) / maxDay) * 100, 1.5);
            const pLeft = (p.early_start / maxDay) * 100;
            const pWidth = Math.max(((p.early_finish - p.early_start) / maxDay) * 100, 1.5);
            const delta = p.early_finish - b.early_finish;

            return (
              <tr key={b.activity_id}>
                <td>
                  <div style={{ fontWeight: 600 }}>{b.name}</div>
                  <div className="mono" style={{ fontSize: 11, color: "var(--ink-muted)" }}>
                    {b.activity_id} · {b.activity_type}
                  </div>
                </td>
                <td className="mono">
                  {p.is_critical ? (
                    <span className="badge badge-red">0d CRIT</span>
                  ) : (
                    <span className="badge badge-green">{p.total_float}d float</span>
                  )}
                </td>
                <td className="mono">
                  <div>
                    Base: D{b.early_start}–D{b.early_finish}
                  </div>
                  <div style={{ color: delta > 0 ? "var(--status-red)" : "var(--status-green)" }}>
                    Plan: D{p.early_start}–D{p.early_finish} ({delta >= 0 ? `+${delta}d` : `${delta}d`})
                  </div>
                </td>
                <td>
                  <div style={{ position: "relative", height: 28, background: "#f3f2ed", borderRadius: 3 }}>
                    <div
                      title={`Baseline: Day ${b.early_start}-${b.early_finish}`}
                      style={{
                        position: "absolute",
                        top: 3,
                        left: `${bLeft}%`,
                        width: `${bWidth}%`,
                        height: 9,
                        background: "#8fa2ad",
                        borderRadius: 2,
                      }}
                    />
                    <div
                      title={`Recovery Plan: Day ${p.early_start}-${p.early_finish}`}
                      style={{
                        position: "absolute",
                        top: 15,
                        left: `${pLeft}%`,
                        width: `${pWidth}%`,
                        height: 10,
                        background: p.is_critical ? "#b5473d" : "#28745b",
                        borderRadius: 2,
                      }}
                    />
                  </div>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
};
