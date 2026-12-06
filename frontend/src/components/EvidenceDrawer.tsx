import React, { useEffect, useState } from "react";
import { fetchDocumentContent } from "../api";
import type { EvidenceItem, EvidenceValidationResult } from "../types";

interface EvidenceDrawerProps {
  projectId: string;
  title: string;
  evidence: EvidenceItem[];
  validations?: EvidenceValidationResult[];
  onClose: () => void;
}

export const EvidenceDrawer: React.FC<EvidenceDrawerProps> = ({
  projectId,
  title,
  evidence,
  validations = [],
  onClose,
}) => {
  const [pagePreview, setPagePreview] = useState<{ filename: string; page: number; text: string } | null>(null);
  const [loadingPage, setLoadingPage] = useState(false);

  useEffect(() => {
    setPagePreview(null);
  }, [title, evidence]);

  const loadSourcePage = async (ev: EvidenceItem) => {
    setLoadingPage(true);
    try {
      const data = await fetchDocumentContent(projectId, ev.filename, ev.page ?? undefined);
      const text =
        typeof data.text === "string"
          ? data.text
          : JSON.stringify(data.rows ?? data.pages ?? data, null, 2);
      setPagePreview({
        filename: ev.filename,
        page: ev.page ?? 1,
        text,
      });
    } catch (err) {
      setPagePreview({
        filename: ev.filename,
        page: ev.page ?? 1,
        text: `Failed to load source preview: ${String(err)}`,
      });
    } finally {
      setLoadingPage(false);
    }
  };

  return (
    <div className="evidence-drawer" role="dialog" aria-label="Evidence Drawer">
      <div
        style={{
          padding: "16px 18px",
          borderBottom: "1px solid rgba(255, 255, 255, 0.1)",
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          background: "var(--deep-ink)",
          color: "#FCFBF8",
        }}
      >
        <div>
          <div
            style={{
              fontSize: 10.5,
              fontWeight: 700,
              letterSpacing: "0.08em",
              color: "#D39262",
              textTransform: "uppercase",
            }}
          >
            Source Evidence Inspector
          </div>
          <div style={{ fontWeight: 700, fontSize: 14, marginTop: 2 }}>{title}</div>
        </div>
        <button className="btn" onClick={onClose} style={{ height: 28, padding: "0 11px" }}>
          Close
        </button>
      </div>

      <div className="evidence-drawer-body">
        {evidence.length === 0 ? (
          <div className="callout-banner callout-hypothetical">
            No source evidence attached to this record. Any unverified claim must remain UNRESOLVED.
          </div>
        ) : (
          evidence.map((ev, idx) => {
            const val = validations[idx];
            return (
              <div key={`${ev.document_id}-${idx}`} className="panel" style={{ padding: 12 }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 6 }}>
                  <span className="mono" style={{ fontWeight: 700 }}>
                    {ev.filename} {ev.page ? `p.${ev.page}` : ev.row_id ? `row ${ev.row_id}` : ""}
                  </span>
                  {val ? (
                    <span
                      className={`badge ${
                        val.status === "verified_verbatim"
                          ? "badge-green"
                          : val.status === "verified_normalized"
                            ? "badge-blue"
                            : "badge-red"
                      }`}
                    >
                      {val.status.toUpperCase()}
                    </span>
                  ) : (
                    <span className="badge badge-neutral">{ev.role}</span>
                  )}
                </div>

                <div className="quote-box">{ev.quote}</div>

                <div className="mono" style={{ fontSize: 11, color: "var(--ink-muted)", marginTop: 6 }}>
                  SHA-256: {ev.document_hash.slice(0, 16)}... | Method: {ev.extraction_method}
                </div>
                {val && (
                  <div style={{ fontSize: 11.5, color: "var(--ink-secondary)", marginTop: 4 }}>
                    {val.details} (Relevance: {(val.relevance_score * 100).toFixed(0)}%)
                  </div>
                )}

                <div style={{ marginTop: 8 }}>
                  <button
                    className="btn"
                    style={{ height: 26, fontSize: 11.5 }}
                    onClick={() => loadSourcePage(ev)}
                    disabled={loadingPage}
                  >
                    {loadingPage ? "Loading..." : "Inspect Canonical Source"}
                  </button>
                </div>
              </div>
            );
          })
        )}

        {pagePreview && (
          <div className="panel" style={{ padding: 12, background: "var(--bg-canvas)" }}>
            <div style={{ fontWeight: 700, fontSize: 12, marginBottom: 6 }}>
              Source Context: {pagePreview.filename} (Page/Section {pagePreview.page})
            </div>
            <pre
              className="mono"
              style={{
                margin: 0,
                fontSize: 11,
                whiteSpace: "pre-wrap",
                maxHeight: 280,
                overflowY: "auto",
              }}
            >
              {pagePreview.text}
            </pre>
          </div>
        )}
      </div>
    </div>
  );
};
