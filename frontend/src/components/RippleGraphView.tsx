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
    case "DELAYED":
      return { border: "#B4473E", bg: "#FAECEA", badge: "#B4473E" };
    case "UNRESOLVED":
      return { border: "#B68A32", bg: "#FAF3E4", badge: "#9C7321" };
    case "SATISFIED":
      return { border: "#34765C", bg: "#ECF4EF", badge: "#34765C" };
    case "REVALIDATION":
      return { border: "#29443C", bg: "#EAEFF0", badge: "#29443C" };
    default:
      return { border: "#B0A99D", bg: "#FCFBF8", badge: "#5A635F" };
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

    const colSpacing = viewMode === "focused" ? 315 : 285;
    const rowSpacing = viewMode === "focused" ? 132 : 108;
    const nodeW = viewMode === "focused" ? 225 : 205;

    const colNums = Object.keys(byCol).map(Number);
    const minCol = colNums.length > 0 ? Math.min(...colNums) : 0;

    const nodes: Node[] = [];
    Object.entries(byCol).forEach(([colStr, list]) => {
      const col = Number(colStr) - minCol;
      list.forEach((n, rowIdx) => {
        const st = statusStyle(n.status);
        const isSel = selectedNodeId === n.node_id;
        const isSpec = n.node_type === "SPECIFICATION";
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
                    color: isSpec ? "#B87543" : st.badge,
                    fontFamily: "var(--font-mono)",
                    display: "flex",
                    justifyContent: "space-between",
                    gap: 6,
                    letterSpacing: "0.03em",
                  }}
                >
                  <span>{n.node_type.replace(/_/g, " ")}</span>
                  <span>{n.status}</span>
                </div>
                <div
                  style={{
                    fontSize: 12.8,
                    fontWeight: 600,
                    color: "#182724",
                    marginTop: 5,
                    lineHeight: 1.32,
                  }}
                >
                  {n.label}
                </div>
              </div>
            ),
          },
          style: {
            width: nodeW,
            border: `${isSel ? 2.5 : 1.5}px solid ${isSel ? "#B87543" : isSpec ? "#B87543" : st.border}`,
            background: isSpec ? "#FCFBF8" : st.bg,
            borderRadius: 2,
            padding: "10px 12px",
            boxShadow: isSel
              ? "0 0 0 3px rgba(184, 117, 67, 0.26)"
              : "0 1px 2px rgba(24, 39, 36, 0.06)",
          },
        });
      });
    });

    const edges: Edge[] = impact.graph_edges
      .filter((e) => keptSet.has(e.source) && keptSet.has(e.target))
      .map((e: GraphEdgeData) => {
        const st = statusStyle(e.status);
        const highlight = Boolean(selectedNodeId && (e.source === selectedNodeId || e.target === selectedNodeId));
        const edgeColor = highlight ? "#B87543" : st.border;
        return {
          id: e.edge_id,
          source: e.source,
          target: e.target,
          type: "smoothstep",
          label: e.edge_type
            .replace(/^REQUIREMENT_/, "")
            .replace(/^PURCHASE_ORDER_/, "")
            .replace(/^EQUIPMENT_/, "")
            .replace(/^ACTIVITY_/, "")
            .replace(/_/g, " "),
          labelStyle: {
            fontSize: 9.5,
            fill: highlight ? "#182724" : "#343C39",
            fontWeight: highlight ? 700 : 500,
            fontFamily: "var(--font-mono)",
          },
          labelBgStyle: { fill: "#FCFBF8", fillOpacity: 0.92 },
          labelBgPadding: [4, 2],
          animated: e.status === "VIOLATED",
          style: {
            stroke: edgeColor,
            strokeWidth: highlight ? 2.5 : e.status === "VIOLATED" ? 2 : 1.4,
          },
          markerEnd: { type: MarkerType.ArrowClosed, color: edgeColor },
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
    <>
      <div className="editorial-header">
        <div>
          <div className="editorial-eyebrow">Causal Propagation Topology</div>
          <h2 className="editorial-title">Procurement Dependency Ripple Graph</h2>
          <p className="editorial-sub">{pathSummary}</p>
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

      <div className="panel" style={{ padding: "12px 16px 16px" }}>
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            gap: 16,
            marginBottom: 12,
            paddingBottom: 10,
            borderBottom: "1px solid var(--hairline)",
            flexWrap: "wrap",
          }}
        >
          <div style={{ display: "flex", gap: 18, fontSize: 12, flexWrap: "wrap" }}>
            <span className="status-inline">
              <span className="status-dot" style={{ background: "#B4473E" }} />
              VIOLATED — Confirmed breach
            </span>
            <span className="status-inline">
              <span className="status-dot" style={{ background: "#34765C" }} />
              SATISFIED — Preserved
            </span>
            <span className="status-inline">
              <span className="status-dot" style={{ background: "#B68A32" }} />
              UNRESOLVED — Missing evidence
            </span>
            <span className="status-inline">
              <span className="status-dot" style={{ background: "#29443C" }} />
              REVALIDATION — Admin review
            </span>
            <span className="status-inline">
              <span className="status-dot" style={{ background: "#8F8A80" }} />
              UNAFFECTED — Isolated
            </span>
          </div>
          <div style={{ fontSize: 11.5, color: "var(--ink-muted)" }}>
            Click any node to highlight causal edges &amp; inspect source evidence
          </div>
        </div>

        <div
          style={{
            height: "clamp(430px, calc(100vh - 290px), 560px)",
            border: "1px solid var(--hairline)",
            borderRadius: 2,
            background: "#FCFBF8",
          }}
        >
          <ReactFlow
            key={`${viewMode}-${activeFocusId}-${statusFilter}`}
            nodes={rfNodes}
            edges={rfEdges}
            onNodeClick={handleNodeClick}
            fitView
            fitViewOptions={{ padding: 0.14 }}
            minZoom={0.25}
            maxZoom={1.5}
          >
            <Background gap={20} color="#DFD9CE" />
            <Controls />
            <MiniMap
              nodeStrokeWidth={2}
              maskColor="rgba(24, 39, 36, 0.08)"
              style={{ border: "1px solid #DED8CD", background: "#F3F0E9" }}
            />
          </ReactFlow>
        </div>
      </div>
    </>
  );
};
