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
  const poNodes = useMemo(
    () => impact.graph_nodes.filter((n) => n.node_type === "PURCHASE_ORDER"),
    [impact.graph_nodes]
  );
  const reqNodes = useMemo(
    () => impact.graph_nodes.filter((n) => n.node_type === "REQUIREMENT"),
    [impact.graph_nodes]
  );

  // Default to the first VIOLATED or UNRESOLVED Purchase Order for a crisp causal trace (~8 nodes),
  // rather than expanding all siblings from SPEC-REV-LATEST.
  const defaultFocusId = useMemo(() => {
    const vPo = poNodes.find((p) => p.status === "VIOLATED") ?? poNodes.find((p) => p.status === "UNRESOLVED");
    if (vPo) return vPo.node_id;
    const vReq = reqNodes.find((r) => r.status === "VIOLATED") ?? reqNodes.find((r) => r.status === "UNRESOLVED");
    return vReq?.node_id ?? poNodes[0]?.node_id ?? reqNodes[0]?.node_id ?? "ALL";
  }, [poNodes, reqNodes]);

  const [statusFilter, setStatusFilter] = useState<string>("ALL");
  const [focusId, setFocusId] = useState<string>(defaultFocusId);
  const [viewMode, setViewMode] = useState<"focused" | "full">("focused");
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);
  const [expandedIds, setExpandedIds] = useState<string[]>([]);

  const activeFocusId = viewMode === "full" ? "ALL" : focusId === "ALL" ? defaultFocusId : focusId;

  const { rfNodes, rfEdges, pathSummary } = useMemo(() => {
    let allowedIds: Set<string> | null = null;
    if (activeFocusId !== "ALL") {
      allowedIds = new Set<string>([activeFocusId]);
      const upSet = new Set<string>([activeFocusId]);
      const downSet = new Set<string>([activeFocusId]);

      // 1. Upstream causal trace (NEVER expand downstream out of SPECIFICATION root!)
      let chg = true;
      while (chg) {
        chg = false;
        for (const e of impact.graph_edges) {
          if (upSet.has(e.target) && !upSet.has(e.source)) {
            if (e.source !== "SPEC-REV-LATEST") {
              upSet.add(e.source);
            }
            allowedIds.add(e.source);
            chg = true;
          }
        }
      }

      // 2. Downstream causal trace (Equipment -> PO -> Submittal/Inventory -> Delivery -> Install -> Milestone)
      chg = true;
      while (chg) {
        chg = false;
        for (const e of impact.graph_edges) {
          if (downSet.has(e.source) && !downSet.has(e.target)) {
            downSet.add(e.target);
            allowedIds.add(e.target);
            chg = true;
          }
          // Include direct Submittal / Inventory nodes pointing into kept PO/Delivery targets
          if (
            (e.edge_type === "SUBMITTAL_APPROVES" || e.edge_type === "INVENTORY_ALLOCATED_TO") &&
            downSet.has(e.target) &&
            !allowedIds.has(e.source)
          ) {
            allowedIds.add(e.source);
            chg = true;
          }
        }
      }

      // Include immediate Purchase Order / Equipment / Upstream Requirement links
      // without walking downstream out of SPECIFICATION root.
      let extraChanged = true;
      while (extraChanged) {
        extraChanged = false;
        for (const e of impact.graph_edges) {
          if (e.edge_type === "PURCHASE_ORDER_CONTAINS" && allowedIds.has(e.source) && !allowedIds.has(e.target)) {
            allowedIds.add(e.target);
            extraChanged = true;
          }
          if (e.edge_type === "REQUIREMENT_APPLIES_TO" && allowedIds.has(e.target) && !allowedIds.has(e.source)) {
            allowedIds.add(e.source);
            extraChanged = true;
          }
          if (e.edge_type === "DOCUMENT_DESCRIBES" && allowedIds.has(e.target) && !allowedIds.has(e.source)) {
            allowedIds.add(e.source);
            extraChanged = true;
          }
        }
      }

      // On-demand branch expansion around clicked/expanded nodes
      for (const expId of expandedIds) {
        allowedIds.add(expId);
        for (const e of impact.graph_edges) {
          if (e.source === expId && e.source !== "SPEC-REV-LATEST") allowedIds.add(e.target);
          if (e.target === expId) allowedIds.add(e.source);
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

    const colSpacing = viewMode === "focused" ? 280 : 255;
    const rowSpacing = viewMode === "focused" ? 128 : 106;
    const nodeW = viewMode === "focused" ? 240 : 210;

    const nodes: Node[] = [];
    Object.entries(byCol).forEach(([colStr, list]) => {
      const col = Number(colStr);
      list.forEach((n, rowIdx) => {
        const st = statusStyle(n.status);
        const isSel = selectedNodeId === n.node_id;
        nodes.push({
          id: n.node_id,
          position: { x: col * colSpacing, y: rowIdx * rowSpacing },
          data: {
            label: (
              <div style={{ textAlign: "left" }}>
                <div
                  style={{
                    fontSize: 10,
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
                <div style={{ fontSize: 12.2, fontWeight: 600, color: "#182832", marginTop: 4, lineHeight: 1.3 }}>
                  {n.label}
                </div>
              </div>
            ),
          },
          style: {
            width: nodeW,
            border: `${isSel ? 2.5 : 1.5}px solid ${st.border}`,
            background: st.bg,
            borderRadius: 4,
            padding: "9px 11px",
            boxShadow: isSel ? "0 0 0 3px rgba(52, 86, 106, 0.25)" : "0 1px 3px rgba(24,40,50,0.06)",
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
          labelStyle: { fontSize: 9.5, fill: "#4a5964", fontFamily: "var(--font-mono)" },
          animated: e.status === "VIOLATED",
          style: {
            stroke: highlight ? "#182832" : st.border,
            strokeWidth: highlight ? 2.5 : e.status === "VIOLATED" ? 2 : 1.3,
          },
          markerEnd: { type: MarkerType.ArrowClosed, color: highlight ? "#182832" : st.border },
        };
      });

    const vCount = filteredNodes.filter((n) => n.node_type === "PURCHASE_ORDER" && n.status === "VIOLATED").length;
    const sCount = filteredNodes.filter((n) => n.node_type === "PURCHASE_ORDER" && n.status === "SATISFIED").length;
    const uCount = filteredNodes.filter((n) => n.node_type === "PURCHASE_ORDER" && n.status === "UNRESOLVED").length;

    return {
      rfNodes: nodes,
      rfEdges: edges,
      pathSummary: `${viewMode === "focused" ? "Focused causal trace" : "Complete dependency graph"}: ${filteredNodes.length} of ${impact.graph_nodes.length} nodes & ${edges.length} evidence-backed edges (${sCount} satisfied, ${vCount} violated, ${uCount} unresolved POs).`,
    };
  }, [impact, statusFilter, activeFocusId, viewMode, selectedNodeId, expandedIds]);

  const handleNodeClick = (_: React.MouseEvent, node: Node) => {
    setSelectedNodeId(node.id);
    if (!expandedIds.includes(node.id)) {
      setExpandedIds((prev) => [...prev, node.id]);
    }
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
          <div style={{ fontSize: 12, color: "var(--ink-secondary)" }}>{pathSummary}</div>
        </div>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
          <button
            className={`btn ${viewMode === "focused" ? "btn-primary" : ""}`}
            onClick={() => setViewMode("focused")}
          >
            Focused Path
          </button>
          <button
            className={`btn ${viewMode === "full" ? "btn-primary" : ""}`}
            onClick={() => setViewMode("full")}
          >
            Full Graph ({impact.graph_nodes.length} nodes)
          </button>
          {viewMode === "focused" && (
            <>
              <select
                className="select-input"
                aria-label="Select requirement or purchase order path"
                value={activeFocusId}
                onChange={(e) => {
                  setFocusId(e.target.value);
                  setSelectedNodeId(null);
                  setExpandedIds([]);
                }}
              >
                <optgroup label="Purchase Orders">
                  {poNodes.map((p) => (
                    <option key={p.node_id} value={p.node_id}>
                      [{p.status}] {p.label}
                    </option>
                  ))}
                </optgroup>
                <optgroup label="Specification Requirements">
                  {reqNodes.map((r) => (
                    <option key={r.node_id} value={r.node_id}>
                      [{r.status}] {r.label}
                    </option>
                  ))}
                </optgroup>
              </select>
              {expandedIds.length > 0 && (
                <button
                  className="btn"
                  onClick={() => {
                    setExpandedIds([]);
                    setSelectedNodeId(null);
                  }}
                >
                  Reset Focus
                </button>
              )}
            </>
          )}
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

      <div style={{ height: 530, border: "1px solid var(--border-hairline)", borderRadius: 4, background: "#faf9f6" }}>
        <ReactFlow nodes={rfNodes} edges={rfEdges} onNodeClick={handleNodeClick} fitView>
          <Background gap={18} color="#e2e0d8" />
          <Controls />
          <MiniMap nodeStrokeWidth={2} />
        </ReactFlow>
      </div>
    </div>
  );
};
