import React, { useMemo, useState } from "react";
import {
  Background,
  Controls,
  MarkerType,
  MiniMap,
  ReactFlow,
  type Edge,
  type Node,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import type { EvidenceItem, GraphEdgeData, GraphNodeData, ImpactOutput } from "../types";

interface RippleGraphViewProps {
  impact: ImpactOutput;
  onInspectEvidence: (title: string, evidence: EvidenceItem[]) => void;
}

const COLUMN_BY_TYPE: Record<string, number> = {
  SPECIFICATION: 0,
  REQUIREMENT: 1,
  EQUIPMENT: 2,
  PURCHASE_ORDER: 3,
  APPROVAL: 4,
  INVENTORY: 4,
  DELIVERY: 5,
  INSTALLATION: 6,
  MILESTONE: 7,
};

function statusStyle(status: string): { border: string; bg: string; badge: string } {
  switch (status) {
    case "VIOLATED":
      return { border: "#b5473d", bg: "#fbeeed", badge: "#b5473d" };
    case "UNRESOLVED":
      return { border: "#a87827", bg: "#fcf6e8", badge: "#a87827" };
    case "SATISFIED":
      return { border: "#28745b", bg: "#ebf5f1", badge: "#28745b" };
    case "REVALIDATION":
      return { border: "#34566a", bg: "#eaf0f4", badge: "#34566a" };
    case "DELAYED":
      return { border: "#b5473d", bg: "#fbeeed", badge: "#b5473d" };
    default:
      return { border: "#9aa5ad", bg: "#ffffff", badge: "#5e6a73" };
  }
}

export const RippleGraphView: React.FC<RippleGraphViewProps> = ({ impact, onInspectEvidence }) => {
  const [statusFilter, setStatusFilter] = useState<string>("ALL");
  const [reqFilter, setReqFilter] = useState<string>("ALL");
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);

  const reqNodes = useMemo(
    () => impact.graph_nodes.filter((n) => n.node_type === "REQUIREMENT"),
    [impact.graph_nodes]
  );

  // Compute reachable subgraph if a specific requirement filter is active
  const { rfNodes, rfEdges } = useMemo(() => {
    let allowedIds: Set<string> | null = null;
    if (reqFilter !== "ALL") {
      allowedIds = new Set<string>([reqFilter, "SPEC-REV-LATEST"]);
      // BFS forward + include linked PO/Approval/Schedule
      let changed = true;
      while (changed) {
        changed = false;
        for (const e of impact.graph_edges) {
          if (allowedIds.has(e.source) && !allowedIds.has(e.target)) {
            allowedIds.add(e.target);
            changed = true;
          }
          if (
            (e.edge_type === "PURCHASE_ORDER_CONTAINS" || e.edge_type === "SUBMITTAL_APPROVES") &&
            allowedIds.has(e.target) &&
            !allowedIds.has(e.source)
          ) {
            allowedIds.add(e.source);
            changed = true;
          }
        }
      }
    }

    const filteredNodes = impact.graph_nodes.filter((n) => {
      if (allowedIds && !allowedIds.has(n.node_id)) return false;
      if (statusFilter !== "ALL" && n.node_type !== "SPECIFICATION" && n.status !== statusFilter) {
        return false;
      }
      return true;
    });
    const keptSet = new Set(filteredNodes.map((n) => n.node_id));

    const byCol: Record<number, GraphNodeData[]> = {};
    for (const n of filteredNodes) {
      const col = COLUMN_BY_TYPE[n.node_type] ?? 3;
      byCol[col] = byCol[col] ?? [];
      byCol[col].push(n);
    }

    const nodes: Node[] = [];
    Object.entries(byCol).forEach(([colStr, list]) => {
      const col = Number(colStr);
      list.forEach((n, rowIdx) => {
        const st = statusStyle(n.status);
        const isSel = selectedNodeId === n.node_id;
        nodes.push({
          id: n.node_id,
          position: { x: col * 245, y: rowIdx * 105 },
          data: {
            label: (
              <div style={{ textAlign: "left" }}>
                <div
                  style={{
                    fontSize: 9.5,
                    fontWeight: 700,
                    color: st.badge,
                    fontFamily: "var(--font-mono)",
                    display: "flex",
                    justifyContent: "space-between",
                    gap: 6,
                  }}
                >
                  <span>{n.node_type}</span>
                  <span>{n.status}</span>
                </div>
                <div style={{ fontSize: 11.5, fontWeight: 600, color: "#182832", marginTop: 3 }}>
                  {n.label}
                </div>
              </div>
            ),
          },
          style: {
            width: 210,
            border: `${isSel ? 2.5 : 1.5}px solid ${st.border}`,
            background: st.bg,
            borderRadius: 4,
            padding: "8px 10px",
            boxShadow: isSel ? "0 0 0 3px rgba(52, 86, 106, 0.25)" : "none",
          },
        });
      });
    });

    const edges: Edge[] = impact.graph_edges
      .filter((e) => keptSet.has(e.source) && keptSet.has(e.target))
      .map((e: GraphEdgeData) => {
        const st = statusStyle(e.status);
        const highlight = selectedNodeId && (e.source === selectedNodeId || e.target === selectedNodeId);
        return {
          id: e.edge_id,
          source: e.source,
          target: e.target,
          label: e.edge_type.replace(/_/g, " "),
          labelStyle: { fontSize: 9, fill: "#4a5964", fontFamily: "var(--font-mono)" },
          animated: e.status === "VIOLATED",
          style: {
            stroke: highlight ? "#182832" : st.border,
            strokeWidth: highlight ? 2.4 : e.status === "VIOLATED" ? 2 : 1.3,
          },
          markerEnd: { type: MarkerType.ArrowClosed, color: highlight ? "#182832" : st.border },
        };
      });

    return { rfNodes: nodes, rfEdges: edges };
  }, [impact, statusFilter, reqFilter, selectedNodeId]);

  const handleNodeClick = (_: React.MouseEvent, node: Node) => {
    setSelectedNodeId(node.id);
    const matchingEdges = impact.graph_edges.filter(
      (e) => (e.source === node.id || e.target === node.id) && e.evidence.length > 0
    );
    const evs = matchingEdges.flatMap((e) => e.evidence);
    const gNode = impact.graph_nodes.find((n) => n.node_id === node.id);
    onInspectEvidence(gNode?.label ?? node.id, evs);
  };

  return (
    <div className="panel">
      <div className="panel-header">
        <div>
          <h2 className="panel-title">Procurement Dependency Ripple Graph</h2>
          <div style={{ fontSize: 12, color: "var(--ink-secondary)" }}>
            Specification → Requirement → Equipment → Purchase Order → Approval → Delivery → Installation → Milestone
          </div>
        </div>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          <select
            className="select-input"
            aria-label="Filter by requirement"
            value={reqFilter}
            onChange={(e) => setReqFilter(e.target.value)}
          >
            <option value="ALL">All Changed Requirements</option>
            {reqNodes.map((r) => (
              <option key={r.node_id} value={r.node_id}>
                {r.label}
              </option>
            ))}
          </select>
          <select
            className="select-input"
            aria-label="Filter by status"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
          >
            <option value="ALL">All Statuses</option>
            <option value="VIOLATED">Violated Only</option>
            <option value="UNRESOLVED">Unresolved Only</option>
            <option value="SATISFIED">Satisfied Only</option>
          </select>
        </div>
      </div>

      <div style={{ display: "flex", gap: 14, marginBottom: 10, fontSize: 11.5, flexWrap: "wrap" }}>
        <span>
          <span className="badge badge-red">VIOLATED</span> Confirmed failure
        </span>
        <span>
          <span className="badge badge-green">SATISFIED</span> Verified compliant (preserved)
        </span>
        <span>
          <span className="badge badge-amber">UNRESOLVED</span> Missing/conflicting evidence
        </span>
        <span>
          <span className="badge badge-blue">REVALIDATION</span> Admin submittal review
        </span>
        <span>
          <span className="badge badge-neutral">UNAFFECTED</span> No change impact
        </span>
      </div>

      <div style={{ height: 500, border: "1px solid var(--border-hairline)", borderRadius: 4, background: "#faf9f6" }}>
        <ReactFlow nodes={rfNodes} edges={rfEdges} onNodeClick={handleNodeClick} fitView>
          <Background gap={18} color="#e2e0d8" />
          <Controls />
          <MiniMap nodeStrokeWidth={2} />
        </ReactFlow>
      </div>
    </div>
  );
};
