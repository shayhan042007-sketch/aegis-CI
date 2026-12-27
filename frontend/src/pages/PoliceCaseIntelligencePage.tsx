import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ArrowLeft, Check, Network, Play, X } from "lucide-react";
import { Background, Controls, Edge, Node, ReactFlow } from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import {
  ApiError,
  apiRequest,
  EvidenceGraphData,
  IntelCorrelationData,
  IntelEntityData,
  IntelGuidanceData,
  IntelIdentityWindowData,
  IntelPatternData,
  IntelRelationshipData,
} from "../api/client";
import {
  CaseProgressTracker,
  EmptyState,
  ErrorAlert,
  InfoTooltip,
  PageHeader,
  SuccessAlert,
} from "../components/UiPrimitives";
import { PortalLayout } from "../layouts/PortalLayout";

type TabKey = "entities" | "timeline" | "correlations" | "patterns" | "guidance" | "graph";

const ENTITY_NODE_COLORS: Record<string, { bg: string; border: string; text: string }> = {
  PHONE: { bg: "#EAF5EE", border: "#1D7547", text: "#123D2B" },
  PERSON_CANDIDATE: { bg: "#EEF2FF", border: "#4F46E5", text: "#1E1B4B" },
  BANK_ACCOUNT: { bg: "#FEF3C7", border: "#D97706", text: "#78350F" },
  UPI: { bg: "#CCFBF1", border: "#0D9488", text: "#134E4A" },
  IP_ADDRESS: { bg: "#E0F2FE", border: "#0284C7", text: "#0C4A6E" },
  DEVICE: { bg: "#FFE4E6", border: "#E11D48", text: "#881337" },
};

export function PoliceCaseIntelligencePage() {
  const { id } = useParams<{ id: string }>();
  const [tab, setTab] = useState<TabKey>("entities");
  const [entities, setEntities] = useState<IntelEntityData[]>([]);
  const [relationships, setRelationships] = useState<IntelRelationshipData[]>([]);
  const [windows, setWindows] = useState<IntelIdentityWindowData[]>([]);
  const [correlations, setCorrelations] = useState<IntelCorrelationData[]>([]);
  const [patterns, setPatterns] = useState<IntelPatternData[]>([]);
  const [guidance, setGuidance] = useState<IntelGuidanceData[]>([]);
  const [graphData, setGraphData] = useState<EvidenceGraphData | null>(null);
  const [entityFilter, setEntityFilter] = useState("");
  const [selectedEdge, setSelectedEdge] = useState<EvidenceGraphData["edges"][0] | null>(null);
  const [selectedNode, setSelectedNode] = useState<EvidenceGraphData["nodes"][0] | null>(null);

  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    if (!id) return;
    try {
      const [e, r, w, c, p, g, gr] = await Promise.all([
        apiRequest<IntelEntityData[]>(`/police/cases/${id}/intelligence/entities`),
        apiRequest<IntelRelationshipData[]>(`/police/cases/${id}/intelligence/relationships`),
        apiRequest<IntelIdentityWindowData[]>(`/police/cases/${id}/intelligence/identity-history`),
        apiRequest<IntelCorrelationData[]>(`/police/cases/${id}/intelligence/correlations`),
        apiRequest<IntelPatternData[]>(`/police/cases/${id}/intelligence/patterns`),
        apiRequest<IntelGuidanceData[]>(`/police/cases/${id}/intelligence/guidance`),
        apiRequest<EvidenceGraphData>(
          `/police/cases/${id}/intelligence/graph${entityFilter ? `?entity_type=${entityFilter}` : ""}`
        ),
      ]);
      setEntities(e);
      setRelationships(r);
      setWindows(w);
      setCorrelations(c);
      setPatterns(p);
      setGuidance(g);
      setGraphData(gr);
      setError(null);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load intelligence workspace.");
    }
  }, [id, entityFilter]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const handleRunPipeline = async () => {
    if (!id) return;
    setRunning(true);
    setError(null);
    setFeedback(null);
    try {
      await apiRequest(`/police/cases/${id}/intelligence/run-all`, {
        method: "POST",
        body: JSON.stringify({}),
      });
      setFeedback("Deterministic Investigation Intelligence Engine completed.");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Intelligence pipeline failed.");
    } finally {
      setRunning(false);
    }
  };

  const handleReviewRel = async (
    relId: string,
    reviewStatus: "CONFIRMED_BY_IO" | "REJECTED_BY_IO"
  ) => {
    await apiRequest(`/police/intelligence/relationships/${relId}`, {
      method: "PATCH",
      body: JSON.stringify({ review_status: reviewStatus }),
    });
    await loadAll();
  };

  const handleGuidanceStatus = async (gid: string, status: IntelGuidanceData["status"]) => {
    await apiRequest(`/police/intelligence/guidance/${gid}`, {
      method: "PATCH",
      body: JSON.stringify({ status }),
    });
    await loadAll();
  };

  const rfNodes: Node[] = useMemo(() => {
    if (!graphData) return [];
    return graphData.nodes.map((n) => {
      const palette = ENTITY_NODE_COLORS[n.entity_type] ?? {
        bg: "#FFFFFF",
        border: "#718078",
        text: "#18251F",
      };
      return {
        id: n.id,
        position: n.position,
        data: { label: `${n.entity_type}: ${n.label}` },
        style: {
          background: palette.bg,
          color: palette.text,
          border:
            n.confidence_category === "CONFIRMED"
              ? `2px solid ${palette.border}`
              : `2px dashed ${palette.border}`,
          borderRadius: "10px",
          fontSize: "11px",
          fontWeight: 600,
          padding: "8px 12px",
          boxShadow: "0 1px 3px rgba(18, 61, 43, 0.08)",
        },
      };
    });
  }, [graphData]);

  const rfEdges: Edge[] = useMemo(() => {
    if (!graphData) return [];
    return graphData.edges.map((e) => ({
      id: e.id,
      source: e.source,
      target: e.target,
      label: e.relationship_type,
      animated: e.is_inferred,
      style: {
        stroke: e.is_inferred ? "#D97706" : "#1D7547",
        strokeWidth: 1.8,
        strokeDasharray: e.is_inferred ? "5,5" : undefined,
      },
      labelStyle: { fill: "#18251F", fontSize: 10, fontWeight: 600 },
      labelBgStyle: { fill: "#FFFFFF", fillOpacity: 0.9 },
    }));
  }, [graphData]);

  return (
    <PortalLayout
      portalTitle="Intelligence Engine"
      portalSubtitle="Entity Resolution, Correlation, Patterns & Evidence Graph"
    >
      <div className="space-y-6">
        <PageHeader
          title="Investigation Intelligence Engine"
          description="Identify entities, link telecom and financial records, detect behavioural patterns, and inspect the Evidence Graph."
          actions={
            <>
              <Link
                to={`/police/cases/${id}`}
                className="inline-flex items-center gap-1.5 rounded-xl border border-[#DCE6E0] bg-white px-3.5 py-2 text-xs font-semibold text-ink-900 hover:bg-forest-50"
              >
                <ArrowLeft className="h-3.5 w-3.5" />
                Back to Case
              </Link>
              <button
                type="button"
                disabled={running}
                onClick={handleRunPipeline}
                className="inline-flex items-center gap-2 rounded-xl bg-forest-700 px-4 py-2 text-xs font-semibold text-white hover:bg-forest-900 disabled:opacity-50"
              >
                <Play className="h-3.5 w-3.5" />
                {running ? "Running Analysis..." : "Run All Intelligence Modules"}
              </button>
            </>
          }
        />

        {id && (
          <CaseProgressTracker
            caseId={id}
            activeStep="intelligence"
            intelDone={entities.length > 0 || correlations.length > 0}
          />
        )}

        {error && <ErrorAlert message={error} />}
        {feedback && <SuccessAlert message={feedback} />}

        <div className="flex flex-wrap gap-2 border-b border-[#DCE6E0] pb-3">
          {(
            [
              ["entities", `Entities & Links (${entities.length})`],
              ["timeline", `Identity Timeline (${windows.length})`],
              ["correlations", `Correlations (${correlations.length})`],
              ["patterns", `Patterns (${patterns.length})`],
              ["guidance", `Guidance (${guidance.length})`],
              ["graph", `Evidence Graph (${graphData?.node_count ?? 0})`],
            ] as [TabKey, string][]
          ).map(([key, label]) => (
            <button
              key={key}
              type="button"
              onClick={() => setTab(key)}
              className={`rounded-xl px-3.5 py-2 text-xs font-semibold transition ${
                tab === key
                  ? "bg-forest-900 text-white shadow-sm"
                  : "border border-[#DCE6E0] bg-white text-ink-700 hover:bg-forest-50"
              }`}
            >
              {label}
            </button>
          ))}
        </div>

        {tab === "entities" && (
          <div className="grid gap-6 lg:grid-cols-2">
            <div className="rounded-2xl border border-[#DCE6E0] bg-white p-6 shadow-card">
              <h3 className="mb-3 flex items-center gap-1.5 text-sm font-bold text-ink-900">
                Resolved Entities
                <InfoTooltip text="Identifies records that may refer to the same person, phone, device, or account." />
              </h3>
              {entities.length === 0 ? (
                <EmptyState
                  title="No entities extracted yet"
                  description="Click 'Run All Intelligence Modules' above after parsing evidence."
                />
              ) : (
                <div className="max-h-96 space-y-2 overflow-y-auto text-xs">
                  {entities.map((e) => (
                    <div
                      key={e.id}
                      className="rounded-xl border border-[#DCE6E0] bg-forest-50/70 p-3"
                    >
                      <div className="flex items-center justify-between">
                        <span className="font-bold text-forest-700">{e.entity_type}</span>
                        <span className="rounded-full bg-white px-2 py-0.5 text-[10px] font-medium text-ink-500 border border-[#DCE6E0]">
                          {e.confidence_category}
                        </span>
                      </div>
                      <div className="mt-1 font-semibold text-ink-900">{e.display_name}</div>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div className="rounded-2xl border border-[#DCE6E0] bg-white p-6 shadow-card">
              <h3 className="mb-3 text-sm font-bold text-ink-900">
                Candidate &amp; Observed Relationships
              </h3>
              {relationships.length === 0 ? (
                <p className="text-xs text-ink-500">No relationships recorded yet.</p>
              ) : (
                <div className="max-h-96 space-y-2.5 overflow-y-auto text-xs">
                  {relationships.map((r) => (
                    <div
                      key={r.id}
                      className="rounded-xl border border-[#DCE6E0] bg-forest-50/70 p-3.5"
                    >
                      <div className="flex items-center justify-between">
                        <span className="font-bold text-amber-800">
                          {r.relationship_type} • {r.confidence_category}
                        </span>
                        <span className="text-[10px] font-semibold text-ink-500">
                          {r.review_status}
                        </span>
                      </div>
                      <p className="mt-1 text-ink-900">{r.explanation}</p>
                      {r.limitations && (
                        <p className="mt-1 text-[11px] text-ink-500">Limitation: {r.limitations}</p>
                      )}
                      {r.review_status === "PENDING_REVIEW" && (
                        <div className="mt-2.5 flex gap-2">
                          <button
                            type="button"
                            onClick={() => handleReviewRel(r.id, "CONFIRMED_BY_IO")}
                            className="inline-flex items-center gap-1 rounded-lg bg-forest-700 px-2.5 py-1 text-[11px] font-semibold text-white hover:bg-forest-900"
                          >
                            <Check className="h-3 w-3" /> Confirm
                          </button>
                          <button
                            type="button"
                            onClick={() => handleReviewRel(r.id, "REJECTED_BY_IO")}
                            className="inline-flex items-center gap-1 rounded-lg bg-rose-700 px-2.5 py-1 text-[11px] font-semibold text-white hover:bg-rose-800"
                          >
                            <X className="h-3 w-3" /> Reject
                          </button>
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        )}

        {tab === "timeline" && (
          <div className="rounded-2xl border border-[#DCE6E0] bg-white p-6 shadow-card">
            <h3 className="mb-3 flex items-center gap-1.5 text-sm font-bold text-ink-900">
              Identity Lifecycle Ledger
              <InfoTooltip text="Tracks when a phone number was registered to each subscriber so reissued numbers are not confused." />
            </h3>
            {windows.length === 0 ? (
              <p className="text-xs text-ink-500">No subscriber validity windows recorded.</p>
            ) : (
              <div className="space-y-3 text-xs">
                {windows.map((w) => (
                  <div
                    key={w.id}
                    className={`rounded-xl border p-3.5 ${
                      w.is_reissued_conflict
                        ? "border-amber-200 bg-amber-50/80"
                        : "border-[#DCE6E0] bg-forest-50/70"
                    }`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-mono font-bold text-forest-700">
                        {w.identifier_value} → {w.holder_name}
                      </span>
                      {w.is_reissued_conflict && (
                        <span className="rounded-full bg-amber-100 px-2.5 py-0.5 text-[10px] font-bold text-amber-900">
                          REISSUED NUMBER CONFLICT
                        </span>
                      )}
                    </div>
                    <div className="mt-1 text-ink-500">
                      Valid: {w.valid_from ? new Date(w.valid_from).toLocaleString() : "Unknown"} →{" "}
                      {w.valid_to ? new Date(w.valid_to).toLocaleString() : "Active / Unspecified"}
                    </div>
                    {w.conflict_note && (
                      <p className="mt-1 font-medium text-amber-900">{w.conflict_note}</p>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {tab === "correlations" && (
          <div className="space-y-3">
            {correlations.length === 0 ? (
              <EmptyState
                title="No cross-record correlations yet"
                description="Run the Intelligence Engine after parsing telecom and financial evidence."
              />
            ) : (
              correlations.map((c) => (
                <div
                  key={c.id}
                  className="rounded-2xl border border-[#DCE6E0] bg-white p-5 text-xs shadow-card"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-bold text-forest-900">{c.title}</span>
                    <span className="rounded-full border border-amber-200 bg-amber-50 px-2.5 py-0.5 text-[10px] font-semibold text-amber-900">
                      {c.attribution_grade}
                    </span>
                  </div>
                  <p className="mt-2 text-ink-700">{c.explanation}</p>
                  {c.limitations && (
                    <p className="mt-1.5 text-ink-500">Limitation: {c.limitations}</p>
                  )}
                </div>
              ))
            )}
          </div>
        )}

        {tab === "patterns" && (
          <div className="space-y-3">
            {patterns.length === 0 ? (
              <EmptyState
                title="No behavioural patterns detected yet"
                description="Run the Intelligence Engine to check for recurring activity and temporal sequences."
              />
            ) : (
              patterns.map((p) => (
                <div
                  key={p.id}
                  className="rounded-2xl border border-[#DCE6E0] bg-white p-5 text-xs shadow-card"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-bold text-ink-900">{p.title}</span>
                    <span className="rounded-full bg-amber-100 px-2.5 py-0.5 text-[10px] font-semibold text-amber-900">
                      {p.pattern_type} • {p.severity_hint}
                    </span>
                  </div>
                  <p className="mt-2 text-ink-700">{p.explanation}</p>
                  {p.alternative_explanations && (
                    <p className="mt-1.5 text-ink-500">
                      Alternative explanation: {p.alternative_explanations}
                    </p>
                  )}
                  {p.limitations && (
                    <p className="mt-1 text-ink-500">Limitation: {p.limitations}</p>
                  )}
                </div>
              ))
            )}
          </div>
        )}

        {tab === "guidance" && (
          <div className="space-y-3">
            {guidance.length === 0 ? (
              <EmptyState
                title="No investigation guidance items"
                description="Run the Intelligence Engine to identify missing records or verification tasks."
              />
            ) : (
              guidance.map((g) => (
                <div
                  key={g.id}
                  className="rounded-2xl border border-[#DCE6E0] bg-white p-5 text-xs shadow-card"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-bold text-ink-900">{g.title}</span>
                    <div className="flex items-center gap-2">
                      <span className="rounded-full bg-amber-100 px-2.5 py-0.5 text-[10px] font-bold text-amber-900">
                        {g.priority}
                      </span>
                      <select
                        value={g.status}
                        onChange={(e) =>
                          handleGuidanceStatus(g.id, e.target.value as IntelGuidanceData["status"])
                        }
                        className="rounded-lg border border-[#DCE6E0] bg-forest-50 px-2.5 py-1 text-[11px] font-medium text-ink-900"
                      >
                        <option value="OPEN">OPEN</option>
                        <option value="ACKNOWLEDGED">ACKNOWLEDGED</option>
                        <option value="COMPLETED">COMPLETED</option>
                        <option value="DISMISSED">DISMISSED</option>
                      </select>
                    </div>
                  </div>
                  <p className="mt-2 text-ink-700">{g.reason}</p>
                  <p className="mt-1.5 font-semibold text-forest-700">
                    Next Action: {g.suggested_action}
                  </p>
                  <p className="mt-1 text-ink-500">Uncertainty: {g.missing_or_uncertain}</p>
                </div>
              ))
            )}
          </div>
        )}

        {tab === "graph" && (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[#DCE6E0] bg-white p-4 text-xs shadow-card">
              <div className="flex items-center gap-2 text-ink-700">
                <Network className="h-4 w-4 text-forest-700" />
                <span>
                  Solid green edge = Direct observation • Dashed amber edge = Inferred/Candidate
                </span>
              </div>
              <select
                value={entityFilter}
                onChange={(e) => setEntityFilter(e.target.value)}
                className="rounded-xl border border-[#DCE6E0] bg-forest-50 px-3 py-1.5 text-xs text-ink-900"
              >
                <option value="">All Entity Types</option>
                <option value="PHONE">PHONE</option>
                <option value="PERSON_CANDIDATE">PERSON_CANDIDATE</option>
                <option value="BANK_ACCOUNT">BANK_ACCOUNT</option>
                <option value="UPI">UPI</option>
                <option value="IP_ADDRESS">IP_ADDRESS</option>
                <option value="DEVICE">DEVICE</option>
              </select>
            </div>

            <div className="h-[480px] overflow-hidden rounded-2xl border border-[#DCE6E0] bg-white shadow-card">
              <ReactFlow
                nodes={rfNodes}
                edges={rfEdges}
                onNodeClick={(_, node) => {
                  const found = graphData?.nodes.find((n) => n.id === node.id) ?? null;
                  setSelectedNode(found);
                  setSelectedEdge(null);
                }}
                onEdgeClick={(_, edge) => {
                  const found = graphData?.edges.find((e) => e.id === edge.id) ?? null;
                  setSelectedEdge(found);
                  setSelectedNode(null);
                }}
                fitView
              >
                <Background color="#DCE6E0" gap={20} />
                <Controls />
              </ReactFlow>
            </div>

            {selectedNode && (
              <div className="rounded-2xl border border-[#DCE6E0] bg-white p-4 text-xs shadow-card">
                <div className="font-bold text-forest-900">
                  Selected Entity: {selectedNode.entity_type} — {selectedNode.label}
                </div>
                <p className="mt-1 text-ink-500">
                  Confidence Category: {selectedNode.confidence_category}
                </p>
              </div>
            )}

            {selectedEdge && (
              <div className="rounded-2xl border border-forest-500/40 bg-forest-100 p-4 text-xs">
                <div className="font-bold text-forest-900">
                  Selected Relationship: {selectedEdge.relationship_type} (
                  {selectedEdge.confidence_category})
                </div>
                <p className="mt-1 text-ink-900">{selectedEdge.explanation}</p>
                {selectedEdge.limitations && (
                  <p className="mt-1 text-ink-700">Limitation: {selectedEdge.limitations}</p>
                )}
              </div>
            )}
          </div>
        )}
      </div>
    </PortalLayout>
  );
}
