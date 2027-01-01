import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ArrowLeft, Check, Network, Play, X } from "lucide-react";
import { Background, Controls, Edge, Node, ReactFlow } from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import {
  ApiError,
  apiRequest,
  EvidenceGraphData,
  FlowSageSuggestionsData,
  LeadRankingSuggestionsData,
  LeadDisposition,
  LeadDispositionHistoryData,
  UnifiedIntelligenceSuggestionsData,
  IntelCorrelationData,
  IntelEntityData,
  IntelGuidanceData,
  IntelIdentityWindowData,
  IntelPatternData,
  IntelRelationshipData,
  TamilNameTwinsData,
  ScamTypologyResultsData,
  ScamTypologySuggestionData,
  ScamTypologyReviewDecision,
  ScamTypologyReviewHistoryData,
  MoFingerprintSuggestionsData,
  BehaviourShiftData,
  GapPredictorData,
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
import { AIExplanationComparison } from "./AIExplanationComparison";

type TabKey = "entities" | "timeline" | "correlations" | "patterns" | "guidance" | "graph" | "tamil-name-twins" | "scam-typologies" | "mo-fingerprint" | "flow-suggestions" | "lead-ranking" | "unified-intelligence" | "advisory-modules" | "comparison";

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
  const [flowSuggestions, setFlowSuggestions] = useState<FlowSageSuggestionsData | null>(null);
  const [flowSuggestionsLoading, setFlowSuggestionsLoading] = useState(false);
  const [flowSuggestionsError, setFlowSuggestionsError] = useState<string | null>(null);
  const [leadRankingSuggestions, setLeadRankingSuggestions] = useState<LeadRankingSuggestionsData | null>(null);
  const [leadRankingLoading, setLeadRankingLoading] = useState(false);
  const [leadRankingError, setLeadRankingError] = useState<string | null>(null);
  const [leadReviewHistory, setLeadReviewHistory] = useState<LeadDispositionHistoryData[]>([]);
  const [leadReviewLoading, setLeadReviewLoading] = useState(false);
  const [leadReviewSubmitting, setLeadReviewSubmitting] = useState<string | null>(null);
  const [leadReviewError, setLeadReviewError] = useState<string | null>(null);
  const [leadReviewSuccess, setLeadReviewSuccess] = useState<string | null>(null);
  const [leadReviewStale, setLeadReviewStale] = useState<string | null>(null);
  const [unifiedSuggestions, setUnifiedSuggestions] = useState<UnifiedIntelligenceSuggestionsData | null>(null);
  const [unifiedLoading, setUnifiedLoading] = useState(false);
  const [unifiedError, setUnifiedError] = useState<string | null>(null);
  const [behaviourShift, setBehaviourShift] = useState<BehaviourShiftData | null>(null);
  const [gapPredictions, setGapPredictions] = useState<GapPredictorData | null>(null);
  const [advisoryLoading, setAdvisoryLoading] = useState(false);
  const [advisoryError, setAdvisoryError] = useState<string | null>(null);
  const [tamilNameTwins, setTamilNameTwins] = useState<TamilNameTwinsData | null>(null);
  const [tamilNameTwinsLoading, setTamilNameTwinsLoading] = useState(false);
  const [tamilNameTwinsError, setTamilNameTwinsError] = useState<string | null>(null);
  const [tamilReviewState, setTamilReviewState] = useState<Record<string, "UNREVIEWED" | "FOLLOW_UP" | "RETAIN_SEPARATE">>({});
  const [scamTypologies, setScamTypologies] = useState<ScamTypologyResultsData | null>(null);
  const [scamTypologyReviews, setScamTypologyReviews] = useState<ScamTypologyReviewHistoryData[]>([]);
  const [scamReviewHistoryError, setScamReviewHistoryError] = useState<string | null>(null);
  const [scamTypologiesLoading, setScamTypologiesLoading] = useState(false);
  const [scamTypologiesError, setScamTypologiesError] = useState<string | null>(null);
  const [scamReviewDecision, setScamReviewDecision] = useState<Record<string, ScamTypologyReviewDecision>>({});
  const [scamReviewRationale, setScamReviewRationale] = useState<Record<string, string>>({});
  const [scamReviewSubmitting, setScamReviewSubmitting] = useState<string | null>(null);
  const [scamReviewFeedback, setScamReviewFeedback] = useState<string | null>(null);
  const [scamReviewError, setScamReviewError] = useState<string | null>(null);
  const [scamTypologyReload, setScamTypologyReload] = useState(0);
  const [moFingerprints, setMoFingerprints] = useState<MoFingerprintSuggestionsData | null>(null);
  const [moFingerprintLoading, setMoFingerprintLoading] = useState(false);
  const [moFingerprintError, setMoFingerprintError] = useState<string | null>(null);
  const [moFingerprintReload, setMoFingerprintReload] = useState(0);
  const [moReviewed, setMoReviewed] = useState<Record<string, "FOLLOW_UP" | "NO_FOLLOW_UP">>({});
  const [leadDispositionSelections, setLeadDispositionSelections] = useState<Record<string, LeadDisposition>>({});
  const [leadRationales, setLeadRationales] = useState<Record<string, string>>({});
  const [leadReload, setLeadReload] = useState(0);
  const leadIdempotencyKeys = useRef(new Map<string, { signature: string; key: string }>());
  const [entityFilter, setEntityFilter] = useState("");
  const [selectedEdge, setSelectedEdge] = useState<EvidenceGraphData["edges"][0] | null>(null);
  const [selectedNode, setSelectedNode] = useState<EvidenceGraphData["nodes"][0] | null>(null);
  const [bookmarks, setBookmarks] = useState<{id:string;item_kind:string;item_id:string;note:string|null}[]>([]);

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
      const bm = await apiRequest<typeof bookmarks>(`/police/cases/${id}/bookmarks`);
      setBookmarks(bm);
      setError(null);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load intelligence workspace.");
    }
  }, [id, entityFilter]);

  const bookmarkGraphItem = async (kind: "ENTITY" | "RELATIONSHIP", itemId: string) => {
    if (!id) return;
    try {
      const note = window.prompt("Optional investigator note for this bookmark:") ?? "";
      const result = await apiRequest<typeof bookmarks[number]>(`/police/cases/${id}/bookmarks`, {method:"POST",body:JSON.stringify({item_kind:kind,item_id:itemId,note:note.trim()||null})});
      setBookmarks((items)=>[result,...items]); setFeedback("Graph item bookmarked for your case review.");
    } catch (err) { setError(err instanceof ApiError ? err.message : "Could not save graph bookmark."); }
  };

  const removeBookmark = async (bookmarkId: string) => {
    try { await apiRequest(`/police/bookmarks/${bookmarkId}`, {method:"DELETE"}); setBookmarks((items)=>items.filter((item)=>item.id!==bookmarkId)); }
    catch (err) { setError(err instanceof ApiError ? err.message : "Could not remove bookmark."); }
  };

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  useEffect(() => {
    if (!id || tab !== "flow-suggestions") return;
    let active = true;
    setFlowSuggestionsLoading(true);
    setFlowSuggestionsError(null);
    apiRequest<FlowSageSuggestionsData>(
      `/police/cases/${id}/intelligence/flow-suggestions?top_k=20`
    )
      .then((result) => {
        if (active) setFlowSuggestions(result);
      })
      .catch((err) => {
        if (active) {
          setFlowSuggestionsError(
            err instanceof ApiError ? err.message : "Could not load GraphSAGE suggestions."
          );
          setFlowSuggestions(null);
        }
      })
      .finally(() => {
        if (active) setFlowSuggestionsLoading(false);
      });
    return () => {
      active = false;
    };
  }, [id, tab]);

  useEffect(() => {
    if (!id || tab !== "lead-ranking") return;
    let active = true;
    setLeadRankingLoading(true);
    setLeadRankingError(null);
    apiRequest<LeadRankingSuggestionsData>(
      `/police/cases/${id}/intelligence/lead-ranking-suggestions?top_k=20`
    )
      .then((result) => {
        if (active) setLeadRankingSuggestions(result);
      })
      .catch((err) => {
        if (active) {
          setLeadRankingError(
            err instanceof ApiError ? err.message : "Could not load lead-ranking suggestions."
          );
          setLeadRankingSuggestions(null);
        }
      })
      .finally(() => {
        if (active) setLeadRankingLoading(false);
      });
    return () => {
      active = false;
    };
  }, [id, tab, leadReload]);

  useEffect(() => {
    if (!id || tab !== "unified-intelligence") return;
    let active = true;
    setUnifiedLoading(true);
    setUnifiedError(null);
    apiRequest<UnifiedIntelligenceSuggestionsData>(
      `/police/cases/${id}/intelligence/unified-suggestions?top_k=20`
    )
      .then((result) => {
        if (active) setUnifiedSuggestions(result);
      })
      .catch((err) => {
        if (active) {
          setUnifiedError(err instanceof ApiError ? err.message : "Could not load unified intelligence suggestions.");
          setUnifiedSuggestions(null);
        }
      })
      .finally(() => {
        if (active) setUnifiedLoading(false);
      });
    return () => {
      active = false;
    };
  }, [id, tab]);

  useEffect(() => {
    if (!id || tab !== "advisory-modules") return;
    let active = true;
    setAdvisoryLoading(true);
    setAdvisoryError(null);
    Promise.all([
      apiRequest<BehaviourShiftData>(`/police/cases/${id}/intelligence/behaviour-shift`),
      apiRequest<GapPredictorData>(`/police/cases/${id}/intelligence/gap-predictor`),
    ]).then(([behaviour, gaps]) => {
      if (active) { setBehaviourShift(behaviour); setGapPredictions(gaps); }
    }).catch((err) => {
      if (active) setAdvisoryError(err instanceof ApiError ? err.message : "Could not load advisory modules.");
    }).finally(() => { if (active) setAdvisoryLoading(false); });
    return () => { active = false; };
  }, [id, tab]);

  useEffect(() => {
    if (!id || tab !== "tamil-name-twins") return;
    let active = true;
    setTamilNameTwinsLoading(true);
    setTamilNameTwinsError(null);
    apiRequest<TamilNameTwinsData>(
      `/police/cases/${id}/intelligence/tamil-name-twins?top_k=30`
    )
      .then((result) => { if (active) setTamilNameTwins(result); })
      .catch((err) => {
        if (active) {
          setTamilNameTwinsError(err instanceof ApiError ? err.message : "Could not load Tamil name candidates.");
          setTamilNameTwins(null);
        }
      })
      .finally(() => { if (active) setTamilNameTwinsLoading(false); });
    return () => { active = false; };
  }, [id, tab]);

  useEffect(() => {
    setTamilReviewState({});
  }, [id]);

  useEffect(() => {
    setScamReviewDecision({});
    setScamReviewRationale({});
  }, [id]);

  useEffect(() => {
    if (!id || tab !== "scam-typologies") return;
    let active = true;
    setScamTypologiesLoading(true);
    setScamTypologiesError(null);
    setScamTypologyReviews([]);
    setScamReviewHistoryError(null);
    Promise.allSettled([
      apiRequest<ScamTypologyResultsData>(`/police/cases/${id}/intelligence/scam-typologies?top_k=8`),
      apiRequest<ScamTypologyReviewHistoryData[]>(`/police/cases/${id}/intelligence/scam-typology-reviews?limit=200`),
    ])
      .then(([suggestionResult, historyResult]) => {
        if (suggestionResult.status === "rejected") throw suggestionResult.reason;
        if (active) {
          setScamTypologies(suggestionResult.value);
          if (historyResult.status === "fulfilled") {
            setScamTypologyReviews(historyResult.value);
            setScamReviewHistoryError(null);
          } else {
            setScamReviewHistoryError(historyResult.reason instanceof ApiError ? historyResult.reason.message : "Review history could not be loaded.");
          }
          setScamReviewError(null);
        }
      })
      .catch((err) => {
        if (active) {
          setScamTypologiesError(err instanceof ApiError ? err.message : "Could not load scam typology analysis.");
          setScamTypologies(null);
        }
      })
      .finally(() => { if (active) setScamTypologiesLoading(false); });
    return () => { active = false; };
  }, [id, tab, scamTypologyReload]);

  useEffect(() => {
    if (!id || tab !== "mo-fingerprint") return;
    let active = true;
    setMoFingerprintLoading(true);
    setMoFingerprintError(null);
    apiRequest<MoFingerprintSuggestionsData>(`/police/cases/${id}/intelligence/mo-fingerprint-suggestions?top_k=10&minimum_score=20`)
      .then((result) => { if (active) setMoFingerprints(result); })
      .catch((err) => { if (active) setMoFingerprintError(err instanceof ApiError ? err.message : "Could not compare authorized case fingerprints."); })
      .finally(() => { if (active) setMoFingerprintLoading(false); });
    return () => { active = false; };
  }, [id, tab, moFingerprintReload]);

  const handleScamTypologyReview = async (suggestion: ScamTypologySuggestionData) => {
    if (!id || !scamTypologies) return;
    setScamReviewSubmitting(suggestion.typology_key);
    setScamReviewError(null);
    setScamReviewFeedback(null);
    try {
      const saved = await apiRequest<ScamTypologyReviewHistoryData>(
        `/police/cases/${id}/intelligence/scam-typology-reviews`,
        {
          method: "POST",
          headers: { "Idempotency-Key": crypto.randomUUID() },
          body: JSON.stringify({
            classification_fingerprint: scamTypologies.classification_fingerprint,
            typology_key: suggestion.typology_key,
            model_version: scamTypologies.model_version,
            taxonomy_version: scamTypologies.taxonomy_version,
            decision: scamReviewDecision[suggestion.typology_key] ?? "needs_more_information",
            rationale: scamReviewRationale[suggestion.typology_key]?.trim() || null,
          }),
        }
      );
      setScamTypologyReviews((rows) => [saved, ...rows.filter((row) => row.id !== saved.id)]);
      setScamReviewFeedback(`Investigator review recorded for ${suggestion.label}. This decision does not change evidence or case state.`);
    } catch (err) {
      const message = err instanceof ApiError ? err.message : "Could not record typology review.";
      setScamReviewError(message);
      if (err instanceof ApiError && err.status === 409) setScamReviewFeedback("The typology snapshot is stale. Refresh suggestions before submitting this review.");
    } finally {
      setScamReviewSubmitting(null);
    }
  };

  useEffect(() => {
    if (!id || tab !== "lead-ranking") return;
    let active = true;
    setLeadReviewLoading(true);
    apiRequest<LeadDispositionHistoryData[]>(
      `/police/cases/${id}/intelligence/lead-ranking-review-history?limit=1000`
    )
      .then((rows) => {
        if (active) setLeadReviewHistory(rows);
      })
      .catch((err) => {
        if (active) setLeadReviewError(err instanceof ApiError ? err.message : "Could not load lead disposition history.");
      })
      .finally(() => {
        if (active) setLeadReviewLoading(false);
      });
    return () => {
      active = false;
    };
  }, [id, tab, leadReload]);

  const handleLeadDisposition = async (suggestion: LeadRankingSuggestionsData["suggestions"][number]) => {
    if (!id || !leadRankingSuggestions?.model_version || !leadRankingSuggestions.model_artifact_sha256 || !leadRankingSuggestions.feature_schema_version || !leadRankingSuggestions.graph_snapshot_ref) return;
    const disposition = leadDispositionSelections[suggestion.lead_fingerprint] ?? "investigating";
    const rationale = leadRationales[suggestion.lead_fingerprint]?.trim() || null;
    const request = {
      source_node_ref: suggestion.source.node_id,
      target_node_ref: suggestion.target.node_id,
      lead_fingerprint: suggestion.lead_fingerprint,
      graph_snapshot_ref: leadRankingSuggestions.graph_snapshot_ref,
      model_version: leadRankingSuggestions.model_version,
      model_artifact_sha256: leadRankingSuggestions.model_artifact_sha256,
      feature_schema_version: leadRankingSuggestions.feature_schema_version,
      disposition,
      rationale,
    };
    const signature = JSON.stringify(request);
    const previous = leadIdempotencyKeys.current.get(suggestion.lead_fingerprint);
    const requestKey = previous?.signature === signature ? previous.key : crypto.randomUUID();
    leadIdempotencyKeys.current.set(suggestion.lead_fingerprint, { signature, key: requestKey });
    setLeadReviewSubmitting(suggestion.lead_fingerprint);
    setLeadReviewError(null);
    setLeadReviewStale(null);
    setLeadReviewSuccess(null);
    try {
      const saved = await apiRequest<LeadDispositionHistoryData>(
        `/police/cases/${id}/intelligence/lead-ranking-reviews`,
        {
          method: "POST",
          headers: { "Idempotency-Key": requestKey },
          body: JSON.stringify(request),
        }
      );
      setLeadReviewHistory((rows) => [saved, ...rows.filter((row) => row.id !== saved.id)]);
      setLeadReviewSuccess(`Disposition “${saved.disposition.replace("_", " ")}" recorded for this lead.`);
      leadIdempotencyKeys.current.delete(suggestion.lead_fingerprint);
    } catch (err) {
      const message = err instanceof ApiError ? err.message : "Could not save this lead disposition.";
      if (err instanceof ApiError && err.status === 409) {
        setLeadReviewStale(message);
      } else {
        setLeadReviewError(message);
      }
    } finally {
      setLeadReviewSubmitting(null);
    }
  };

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
              ["tamil-name-twins", "Tamil Name Twins"],
              ["scam-typologies", "Scam Typology Router"],
              ["mo-fingerprint", "MO Fingerprint"],
              ["flow-suggestions", "GraphSAGE Leads"],
              ["lead-ranking", "Lead Ranking Suggestions"],
              ["unified-intelligence", "Unified Intelligence"],
              ["advisory-modules", "Behaviour Shift & Gap Predictor"],
              ["comparison", "AI Explanation Comparison"],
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

        {tab === "tamil-name-twins" && (
          <section className="space-y-4" aria-label="Tamil transliteration name twin suggestions">
            <div className="rounded-2xl border border-amber-300 bg-amber-50 p-4 text-xs text-amber-950 shadow-card">
              <h2 className="font-bold">Tamil Name Twin · investigator review required</h2>
              <p className="mt-1">
                Original source names are compared across Tamil script, Latin transliterations, and mixed-script input. Scores are deterministic similarity measures, not calibrated identity probabilities. These suggestions never merge entities or confirm identity. Review the source records and retain both entity IDs until you make an independent decision.
              </p>
              {tamilNameTwins && <p className="mt-2">Matcher {tamilNameTwins.matcher_version} · {tamilNameTwins.entities_examined} name-bearing entities · {tamilNameTwins.candidate_count} pairs above {tamilNameTwins.minimum_score.toFixed(0)} similarity</p>}
            </div>
            {tamilNameTwinsLoading ? (
              <div className="rounded-2xl border border-[#DCE6E0] bg-white p-6 text-sm text-ink-600 shadow-card">Loading Tamil name suggestions…</div>
            ) : tamilNameTwinsError ? (
              <ErrorAlert message={tamilNameTwinsError} />
            ) : !tamilNameTwins ? (
              <EmptyState title="Tamil name suggestions unavailable" description="Run intelligence after parsing name-bearing evidence, then reload this advisory view." />
            ) : tamilNameTwins.candidates.length === 0 ? (
              <EmptyState title="No Tamil name twin candidates" description={tamilNameTwins.message ?? "No name-bearing entity pairs met the current similarity threshold."} />
            ) : (
              <div className="space-y-3">
                {tamilNameTwins.candidate_set_truncated && <div className="rounded-xl border border-amber-300 bg-amber-50 p-3 text-xs text-amber-950">Candidate input was bounded for this request. Refine the case evidence or review the returned candidates before drawing conclusions.</div>}
                {tamilNameTwins.candidates.map((candidate, index) => {
                  const reviewKey = `${candidate.source_entity_id}:${candidate.target_entity_id}`;
                  return (
                    <article key={reviewKey} className="rounded-2xl border border-[#DCE6E0] bg-white p-4 text-xs shadow-card">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <h3 className="font-bold text-forest-900">UNVERIFIED IDENTITY CANDIDATE · {index + 1}</h3>
                        <span className="rounded-full bg-amber-100 px-2.5 py-1 font-bold text-amber-900">{candidate.category.replace(/_/g, " ")} · similarity {candidate.score.toFixed(1)}%</span>
                      </div>
                      <div className="mt-3 grid gap-3 md:grid-cols-2">
                        <div className="rounded-xl bg-forest-50 p-3">
                          <p className="font-semibold">Source A · entity {candidate.source_entity_id}</p>
                          <p className="mt-1 text-base font-bold text-ink-900">{candidate.source_original_name}</p>
                          <p className="mt-1">Normalized: <span className="font-mono">{candidate.left_normalized}</span></p>
                          <p>Transliteration key: <span className="font-mono">{candidate.left_transliteration}</span></p>
                        </div>
                        <div className="rounded-xl bg-forest-50 p-3">
                          <p className="font-semibold">Source B · entity {candidate.target_entity_id}</p>
                          <p className="mt-1 text-base font-bold text-ink-900">{candidate.target_original_name}</p>
                          <p className="mt-1">Normalized: <span className="font-mono">{candidate.right_normalized}</span></p>
                          <p>Transliteration key: <span className="font-mono">{candidate.right_transliteration}</span></p>
                        </div>
                      </div>
                      <div className="mt-3 rounded-xl border border-[#DCE6E0] p-3">
                        <p className="font-semibold">Explainable similarity signals</p>
                        <p className="mt-1">Characters {candidate.character_similarity.toFixed(1)}% · tokens {candidate.token_similarity.toFixed(1)}% · approximate phonetic key {candidate.phonetic_similarity.toFixed(1)}%</p>
                        <ul className="mt-1 list-inside list-disc text-ink-700">{candidate.matching_reasons.map((reason) => <li key={reason}>{reason}</li>)}</ul>
                      </div>
                      <div className="mt-3 flex flex-wrap items-center gap-2">
                        <label className="font-semibold" htmlFor={`tamil-review-${index}`}>Investigator review (this page view):</label>
                        <select
                          id={`tamil-review-${index}`}
                          value={tamilReviewState[reviewKey] ?? "UNREVIEWED"}
                          onChange={(event) => setTamilReviewState((previous) => ({ ...previous, [reviewKey]: event.target.value as "UNREVIEWED" | "FOLLOW_UP" | "RETAIN_SEPARATE" }))}
                          className="rounded-lg border border-[#DCE6E0] bg-white px-2.5 py-1.5 text-xs font-semibold text-forest-800"
                        >
                          <option value="UNREVIEWED">Not reviewed</option>
                          <option value="FOLLOW_UP">Needs source follow-up</option>
                          <option value="RETAIN_SEPARATE">Reviewed · retain entities separately</option>
                        </select>
                        <span className="text-[10px] text-ink-500">This advisory marker is temporary and is not saved to the case ledger.</span>
                      </div>
                      {(candidate.source_evidence_ids.length > 0 || candidate.source_event_ids.length > 0) && (
                        <div className="mt-3 border-t border-[#E7EEE9] pt-3">
                          <p className="font-semibold">Source provenance</p>
                          {candidate.source_evidence_ids.length > 0 && <ul className="mt-1 list-inside list-disc">{candidate.source_evidence_ids.map((evidenceId) => <li key={evidenceId}><Link to={`/police/evidence/${evidenceId}`} className="font-mono text-forest-800 underline">Review evidence {evidenceId}</Link></li>)}</ul>}
                          {candidate.source_event_ids.length > 0 && <p className="mt-1 break-all">Event IDs: {candidate.source_event_ids.join(", ")}</p>}
                        </div>
                      )}
                    </article>
                  );
                })}
              </div>
            )}
          </section>
        )}

        {tab === "mo-fingerprint" && (
          <section className="space-y-4" aria-label="MO fingerprint case similarity suggestions">
            <div className="rounded-2xl border border-amber-300 bg-amber-50 p-4 text-xs text-amber-950 shadow-card">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h2 className="font-bold">Modus operandi fingerprint · advisory comparison</h2>
                  <p className="mt-1">Operational patterns can help prioritize review. Similarity does not prove a shared offender, identity, or coordinated conduct. Cases are compared only within your active assignments; no cases or entities are linked.</p>
                </div>
                <button type="button" onClick={() => setMoFingerprintReload((value) => value + 1)} className="rounded-lg border border-amber-400 bg-white px-2.5 py-1.5 font-semibold hover:bg-amber-100">Refresh comparison</button>
              </div>
              {moFingerprints && <p className="mt-2">Fingerprint {moFingerprints.fingerprint_version} · similarity {moFingerprints.similarity_version} · source coverage {moFingerprints.source_completeness} ({moFingerprints.source_feature_count} features) · {moFingerprints.authorized_case_count} authorized case(s)</p>}
            </div>
            {moFingerprintLoading ? (
              <div className="rounded-2xl border border-[#DCE6E0] bg-white p-6 text-sm text-ink-600 shadow-card">Comparing operational fingerprints across your assigned cases…</div>
            ) : moFingerprintError ? (
              <ErrorAlert message={moFingerprintError} />
            ) : !moFingerprints ? (
              <EmptyState title="MO comparison unavailable" description="The case comparison could not be loaded. Refresh to try again." />
            ) : moFingerprints.candidates.length === 0 ? (
              <EmptyState title="No similar assigned cases found" description={moFingerprints.message ?? "No case met the current advisory similarity threshold."} />
            ) : (
              <div className="space-y-3">
                {moFingerprints.candidate_set_truncated && <p className="rounded-xl border border-amber-300 bg-amber-50 p-3 text-xs">The authorized comparison set exceeded the service limit; some assigned cases were not compared.</p>}
                {moFingerprints.candidates.map((candidate) => (
                  <article key={candidate.case_id} className="rounded-2xl border border-[#DCE6E0] bg-white p-4 text-xs shadow-card">
                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div><h3 className="text-sm font-bold text-ink-900">Case {candidate.case_number}</h3><p className="mt-1">{candidate.classification} similarity · {candidate.score.toFixed(1)} / 100 · coverage {candidate.completeness}</p></div>
                      <button type="button" onClick={() => setMoReviewed((previous) => ({ ...previous, [candidate.case_id]: previous[candidate.case_id] === "FOLLOW_UP" ? "NO_FOLLOW_UP" : "FOLLOW_UP" }))} className="rounded-lg border border-forest-700 px-3 py-2 font-semibold text-forest-900 hover:bg-forest-50">
                        {moReviewed[candidate.case_id] === "FOLLOW_UP" ? "Reviewed · follow up" : moReviewed[candidate.case_id] === "NO_FOLLOW_UP" ? "Reviewed · no follow up" : "Mark reviewed"}
                      </button>
                    </div>
                    <p className="mt-2">{candidate.explanation}</p>
                    <p className="mt-2 font-semibold">Shared operational indicators ({candidate.shared_indicators.length})</p>
                    {candidate.shared_indicators.length ? <ul className="mt-1 space-y-1">{candidate.shared_indicators.map((indicator) => <li key={indicator.key} className="rounded-lg bg-forest-50 p-2"><span className="font-semibold">{indicator.label}:</span> {indicator.source_value} ↔ {indicator.candidate_value} ({Math.round(indicator.similarity * 100)}% feature match)<br /><span className="text-ink-600">Source refs: {indicator.source_refs.map((ref) => `${ref.kind}:${ref.id}`).join(", ") || "none"} · candidate refs: {indicator.candidate_refs.map((ref) => `${ref.kind}:${ref.id}`).join(", ") || "none"}</span></li>)}</ul> : <p className="mt-1 text-ink-600">No matching dimensions.</p>}
                    <details className="mt-3"><summary className="cursor-pointer font-semibold">Differences and incomplete dimensions</summary><ul className="mt-2 space-y-1">{candidate.differences.map((item) => <li key={item.key}>{item.label}: {item.source_value} vs {item.candidate_value}<br /><span className="text-ink-600">Source refs: {item.source_refs.map((ref) => `${ref.kind}:${ref.id}`).join(", ") || "none"} · candidate refs: {item.candidate_refs.map((ref) => `${ref.kind}:${ref.id}`).join(", ") || "none"}</span></li>)}{candidate.not_comparable_missing_features.map((item) => <li key={`missing-${item.key}`}>Not comparable: {item.label} is only available in {item.available_in_case_id === moFingerprints.source_case_id ? "this case" : `case ${candidate.case_number}`}<br /><span className="text-ink-600">Available references: {[...item.source_refs, ...item.candidate_refs].map((ref) => `${ref.kind}:${ref.id}`).join(", ") || "none"}</span></li>)}{candidate.differences.length === 0 && candidate.not_comparable_missing_features.length === 0 && <li>No differences detected in the compared dimensions.</li>}</ul></details>
                    {candidate.evolving_pattern_signal && <p className="mt-2 rounded-lg border border-sky-200 bg-sky-50 p-2">Possible evolving sequence: {candidate.evolving_pattern_explanation}</p>}
                    <p className="mt-3 break-all text-[10px] text-ink-500">Candidate fingerprint {candidate.fingerprint_version}: {candidate.fingerprint}</p>
                    <p className="mt-1 text-[10px] text-ink-500">Review marker is local to this page and is not saved to the case record.</p>
                  </article>
                ))}
              </div>
            )}
          </section>
        )}

        {tab === "scam-typologies" && (
          <section className="space-y-4" aria-label="Scam typology advisory suggestions">
            <div className="rounded-2xl border border-amber-300 bg-amber-50 p-4 text-xs text-amber-950 shadow-card">
              <h2 className="font-bold">Scam Typology Router · investigative routing aid</h2>
              <p className="mt-1">Rankings combine complaint cues with normalized evidence events, existing graph relationships, correlations, and pattern summaries. A score is not a probability, accusation, or finding of guilt. Typology decisions are investigator-authored and never modify evidence or investigation state.</p>
              {scamTypologies && <div className="mt-2 flex flex-wrap items-center justify-between gap-2"><p>Model {scamTypologies.model_version} · taxonomy {scamTypologies.taxonomy_version} · {scamTypologies.typology_count} taxonomy classes</p><button type="button" onClick={() => setScamTypologyReload((value) => value + 1)} className="rounded-lg border border-amber-400 bg-white px-2.5 py-1.5 font-semibold hover:bg-amber-100">Refresh suggestions</button></div>}
            </div>
            {scamTypologiesLoading ? (
              <div className="rounded-2xl border border-[#DCE6E0] bg-white p-6 text-sm text-ink-600 shadow-card">Analyzing available case indicators…</div>
            ) : scamTypologiesError ? (
              <ErrorAlert message={scamTypologiesError} />
            ) : !scamTypologies?.available ? (
              <EmptyState title="Scam typology analysis unavailable" description="The advisory service could not return a case-scoped classification. Refresh or contact an administrator if the issue persists." />
            ) : scamTypologies.message ? (
              <EmptyState title="No typology-specific indicators found" description={scamTypologies.message} />
            ) : (
              <div className="space-y-3">
                {scamReviewFeedback && <SuccessAlert message={scamReviewFeedback} />}
                {scamReviewError && <ErrorAlert message={scamReviewError} />}
                {scamReviewHistoryError && <ErrorAlert message={`Suggestions are available, but review history is unavailable: ${scamReviewHistoryError}`} />}
                {scamTypologies.suggestions.map((suggestion) => {
                  const history = scamTypologyReviews.filter((row) => row.typology_key === suggestion.typology_key);
                  const badge = suggestion.classification === "STRONG" ? "bg-amber-100 text-amber-950" : suggestion.classification === "POSSIBLE" ? "bg-sky-100 text-sky-950" : "bg-slate-100 text-slate-700";
                  return (
                    <article key={suggestion.typology_key} className="rounded-2xl border border-[#DCE6E0] bg-white p-4 text-xs shadow-card">
                      <div className="flex flex-wrap items-start justify-between gap-2">
                        <div>
                          <h3 className="font-bold text-forest-900">{suggestion.label}</h3>
                          <p className="mt-1 text-ink-600">{suggestion.description}</p>
                        </div>
                        <span className={`rounded-full px-2.5 py-1 font-bold ${badge}`}>{suggestion.classification} · score {suggestion.score.toFixed(1)}/100</span>
                      </div>
                      <p className="mt-3 text-ink-700">{suggestion.explanation}</p>
                      <div className="mt-3 grid gap-3 md:grid-cols-2">
                        <div className="rounded-xl bg-forest-50 p-3">
                          <h4 className="font-semibold">Supporting indicators</h4>
                          {suggestion.indicators.length ? (
                            <ul className="mt-1 space-y-1">{suggestion.indicators.map((indicator) => <li key={indicator.key}><strong>{indicator.label}</strong> (+{indicator.points.toFixed(0)}) — {indicator.basis}</li>)}</ul>
                          ) : <p className="mt-1 text-ink-500">No matching indicators found.</p>}
                        </div>
                        <div className="rounded-xl bg-slate-50 p-3">
                          <h4 className="font-semibold">Missing / contradictory indicators</h4>
                          {suggestion.missing_indicators.length ? <ul className="mt-1 list-inside list-disc">{suggestion.missing_indicators.map((item) => <li key={item}>Not observed: {item}</li>)}</ul> : <p className="mt-1">No missing hallmark indicator reported.</p>}
                          {suggestion.contradictory_indicators.length > 0 && <ul className="mt-1 list-inside list-disc text-rose-800">{suggestion.contradictory_indicators.map((item) => <li key={item}>{item}</li>)}</ul>}
                        </div>
                      </div>
                      {(suggestion.supporting_evidence_ids.length > 0 || suggestion.supporting_event_ids.length > 0) && (
                        <div className="mt-3 border-t border-[#E7EEE9] pt-3">
                          <h4 className="font-semibold">Supporting provenance</h4>
                          {suggestion.supporting_evidence_ids.length > 0 && <ul className="mt-1 list-inside list-disc">{suggestion.supporting_evidence_ids.map((evidenceId) => <li key={evidenceId}><Link to={`/police/evidence/${evidenceId}`} className="font-mono text-forest-800 underline">Review evidence {evidenceId}</Link></li>)}</ul>}
                          {suggestion.supporting_event_ids.length > 0 && <p className="mt-1 break-all">Event IDs: {suggestion.supporting_event_ids.join(", ")}</p>}
                        </div>
                      )}
                      <div className="mt-4 rounded-xl border border-[#DCE6E0] p-3">
                        <h4 className="font-semibold">Record investigator assessment</h4>
                        <p className="mt-1 text-ink-600">This append-only assessment records your review of the current suggestion snapshot only; it does not confirm a crime or change evidence, relationships, or case state.</p>
                        <div className="mt-2 grid gap-2 sm:grid-cols-[minmax(0,1fr)_minmax(0,2fr)_auto]">
                          <select
                            aria-label={`Review decision for ${suggestion.label}`}
                            value={scamReviewDecision[suggestion.typology_key] ?? "needs_more_information"}
                            onChange={(event) => setScamReviewDecision((previous) => ({ ...previous, [suggestion.typology_key]: event.target.value as ScamTypologyReviewDecision }))}
                            className="rounded-lg border border-[#DCE6E0] bg-white px-2.5 py-2 text-xs"
                          >
                            <option value="needs_more_information">Needs more information</option>
                            <option value="supported_for_review">Supported for review</option>
                            <option value="not_supported">Not supported by current evidence</option>
                          </select>
                          <input
                            aria-label={`Optional rationale for ${suggestion.label}`}
                            value={scamReviewRationale[suggestion.typology_key] ?? ""}
                            onChange={(event) => setScamReviewRationale((previous) => ({ ...previous, [suggestion.typology_key]: event.target.value }))}
                            maxLength={1000}
                            placeholder="Optional investigator rationale"
                            className="rounded-lg border border-[#DCE6E0] bg-white px-3 py-2 text-xs"
                          />
                          <button type="button" disabled={scamReviewSubmitting === suggestion.typology_key} onClick={() => void handleScamTypologyReview(suggestion)} className="rounded-lg bg-forest-700 px-3 py-2 font-semibold text-white hover:bg-forest-900 disabled:opacity-50">
                            {scamReviewSubmitting === suggestion.typology_key ? "Saving…" : "Record review"}
                          </button>
                        </div>
                        {history.length > 0 && <div className="mt-3"><h5 className="font-semibold">Previous investigator reviews</h5><ul className="mt-1 space-y-1">{history.slice(0, 5).map((row) => <li key={row.id} className="rounded-lg bg-forest-50 px-2.5 py-2">{row.decision.replace(/_/g, " ")} · {new Date(row.created_at).toLocaleString()}{row.rationale ? ` · ${row.rationale}` : ""}</li>)}</ul></div>}
                      </div>
                    </article>
                  );
                })}
              </div>
            )}
          </section>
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
                <button type="button" onClick={()=>void bookmarkGraphItem("ENTITY",selectedNode.id)} className="mt-3 rounded-lg border border-[#DCE6E0] px-3 py-1.5 font-semibold text-forest-700">Bookmark entity</button>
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
                <button type="button" onClick={()=>void bookmarkGraphItem("RELATIONSHIP",selectedEdge.id)} className="mt-3 rounded-lg border border-[#DCE6E0] px-3 py-1.5 font-semibold text-forest-700">Bookmark relationship</button>
              </div>
            )}
            <section className="rounded-2xl border border-[#DCE6E0] bg-white p-4 shadow-card"><h3 className="text-sm font-bold">My case bookmarks</h3>{bookmarks.length===0?<p className="mt-2 text-xs text-ink-500">No graph items bookmarked in this case.</p>:<ul className="mt-2 space-y-2">{bookmarks.map((item)=><li key={item.id} className="flex items-center justify-between gap-2 rounded-lg bg-forest-50 p-2 text-xs"><span>{item.item_kind} · {item.item_id.slice(0,12)}{item.note?` — ${item.note}`:""}</span><button onClick={()=>void removeBookmark(item.id)} className="font-semibold text-rose-700">Remove</button></li>)}</ul>}<p className="mt-2 text-[10px] text-ink-500">Bookmarks are personal review aids and do not confirm a relationship.</p></section>
          </div>
        )}

        {tab === "flow-suggestions" && (
          <section className="space-y-4" aria-label="GraphSAGE candidate suggestions">
            <div className="rounded-2xl border border-amber-300 bg-amber-50 p-4 text-xs text-amber-950 shadow-card">
              <div className="font-bold">Unverified model-generated investigative leads</div>
              <p className="mt-1">
                Scores rank candidate relationships for investigator review. They do not verify identity,
                establish a relationship, or indicate guilt.
              </p>
              {flowSuggestions?.model_version && (
                <p className="mt-2 text-amber-900">
                  Model {flowSuggestions.model_version} · Feature schema {flowSuggestions.feature_schema_version}
                </p>
              )}
            </div>

            {flowSuggestionsLoading ? (
              <div className="rounded-2xl border border-[#DCE6E0] bg-white p-6 text-sm text-ink-600 shadow-card">
                Loading local GraphSAGE suggestions…
              </div>
            ) : flowSuggestionsError ? (
              <ErrorAlert message={flowSuggestionsError} />
            ) : !flowSuggestions?.available ? (
              <EmptyState
                title="GraphSAGE suggestions unavailable"
                description={flowSuggestions?.message ?? "Local model suggestions could not be loaded."}
              />
            ) : flowSuggestions.leads.length === 0 ? (
              <EmptyState
                title="No candidate suggestions for this case"
                description="The local model found no valid candidate pairs to rank in the current graph."
              />
            ) : (
              <div className="space-y-3">
                {flowSuggestions.leads.map((lead, index) => {
                  const compactRef = (nodeId: string) => {
                    const parts = nodeId.split(":");
                    return (parts[parts.length - 1] || nodeId).slice(-8);
                  };
                  return (
                    <article
                      key={`${lead.source.node_id}-${lead.target.node_id}`}
                      className="rounded-2xl border border-[#DCE6E0] bg-white p-4 text-xs shadow-card"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <h3 className="font-bold text-forest-900">Suggestion {index + 1}</h3>
                        <span className="rounded-full bg-forest-100 px-2.5 py-1 font-bold text-forest-800">
                          Score {(lead.relationship_score * 100).toFixed(1)}%
                        </span>
                      </div>
                      <div className="mt-3 grid gap-2 sm:grid-cols-2">
                        {[lead.source, lead.target].map((node, endpointIndex) => (
                          <div key={`${endpointIndex}-${node.node_id}`} className="rounded-xl bg-forest-50 p-3">
                            <div className="font-semibold text-ink-900">{node.entity_type ?? "Entity"}</div>
                            <div className="mt-1 text-ink-600">Case node …{compactRef(node.node_id)}</div>
                          </div>
                        ))}
                      </div>
                      {(lead.evidence_provenance.source_evidence_ids.length > 0 ||
                        lead.evidence_provenance.source_event_ids.length > 0) && (
                        <div className="mt-3 text-ink-700">
                          <div className="font-semibold">Available source references</div>
                          {lead.evidence_provenance.source_evidence_ids.length > 0 && (
                            <p className="mt-1">
                              Evidence: {lead.evidence_provenance.source_evidence_ids.map(compactRef).join(", ")}
                            </p>
                          )}
                          {lead.evidence_provenance.source_event_ids.length > 0 && (
                            <p className="mt-1">
                              Events: {lead.evidence_provenance.source_event_ids.map(compactRef).join(", ")}
                            </p>
                          )}
                        </div>
                      )}
                    </article>
                  );
                })}
              </div>
            )}
          </section>
        )}

        {tab === "lead-ranking" && (
          <section className="space-y-4" aria-label="Lead ranking suggestions">
            <div className="rounded-2xl border border-amber-300 bg-amber-50 p-4 text-xs text-amber-950 shadow-card">
              <div className="font-bold">LightGBM lead ranking · investigator review required</div>
              <p className="mt-1">
                Scores prioritize candidates for review. They do not establish identity, prove a relationship,
                or indicate guilt. Suggestions never confirm relationships automatically.
              </p>
              <p className="mt-1">
                Dispositions assess only whether a lead is useful for investigative follow-up; they are not proof of identity or guilt.
              </p>
              {leadRankingSuggestions?.model_version && (
                <p className="mt-2 text-amber-900">
                  Model {leadRankingSuggestions.model_version} · Feature schema {leadRankingSuggestions.feature_schema_version}
                </p>
              )}
              {leadRankingSuggestions?.model_artifact_sha256 && (
                <p className="mt-1 break-all text-amber-900">Artifact SHA-256 {leadRankingSuggestions.model_artifact_sha256}</p>
              )}
            </div>
            {leadReviewSuccess && <SuccessAlert message={leadReviewSuccess} />}
            {leadReviewError && <ErrorAlert message={leadReviewError} />}
            {leadReviewStale && (
              <div className="rounded-2xl border border-amber-400 bg-amber-50 p-4 text-xs text-amber-950" role="alert">
                <div className="font-bold">Suggestion is stale</div>
                <p className="mt-1">{leadReviewStale}</p>
                <button
                  type="button"
                  onClick={() => {
                    setLeadReviewStale(null);
                    setLeadReviewError(null);
                    setLeadReviewSuccess(null);
                    setLeadReload((value) => value + 1);
                  }}
                  className="mt-2 rounded-lg bg-amber-900 px-3 py-2 font-semibold text-white"
                >Refresh suggestions</button>
              </div>
            )}
            {leadRankingLoading ? (
              <div className="rounded-2xl border border-[#DCE6E0] bg-white p-6 text-sm text-ink-600 shadow-card">
                Loading lead-ranking suggestions…
              </div>
            ) : leadRankingError ? (
              <ErrorAlert message={leadRankingError} />
            ) : !leadRankingSuggestions?.available ? (
              <EmptyState
                title="Lead-ranking model unavailable"
                description={leadRankingSuggestions?.message ?? "Local model suggestions could not be loaded."}
              />
            ) : leadRankingSuggestions.suggestions.length === 0 ? (
              <EmptyState
                title="No lead-ranking suggestions for this case"
                description="No eligible candidate pairs were available in the current case graph."
              />
            ) : (
              <div className="space-y-3">
                {leadRankingSuggestions.suggestions.map((suggestion, index) => {
                  const compactRef = (value: string) => {
                    const parts = value.split(":");
                    return (parts[parts.length - 1] || value).slice(-8);
                  };
                  const contributions = [
                    ...suggestion.explanation.positive_contributions,
                    ...suggestion.explanation.negative_contributions,
                  ].sort((a, b) => Math.abs(b.shap_contribution) - Math.abs(a.shap_contribution));
                  const reviewEvents = leadReviewHistory.filter(
                    (item) => item.lead_fingerprint === suggestion.lead_fingerprint
                  );
                  const currentDisposition = reviewEvents[0];
                  return (
                    <article
                      key={`${suggestion.source.node_id}-${suggestion.target.node_id}`}
                      className="rounded-2xl border border-[#DCE6E0] bg-white p-4 text-xs shadow-card"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <h3 className="font-bold text-forest-900">UNVERIFIED INVESTIGATIVE LEAD · {index + 1}</h3>
                        <span className="rounded-full bg-forest-100 px-2.5 py-1 font-bold text-forest-800">
                          Score {(suggestion.relevance_score * 100).toFixed(1)}%
                        </span>
                      </div>
                      <div className="mt-3 grid gap-2 sm:grid-cols-2">
                        {[suggestion.source, suggestion.target].map((node, endpointIndex) => (
                          <div key={`${endpointIndex}-${node.node_id}`} className="rounded-xl bg-forest-50 p-3">
                            <div className="font-semibold text-ink-900">{node.entity_type ?? "Entity"}</div>
                            <div className="mt-1 text-ink-600">Case node …{compactRef(node.node_id)}</div>
                          </div>
                        ))}
                      </div>
                      <div className="mt-3 text-ink-700">
                        <div className="font-semibold">Model explanation</div>
                        <p className="mt-1">SHAP contributions are in {suggestion.explanation.contribution_space}.</p>
                        {contributions.length ? (
                          <ul className="mt-1 list-inside list-disc">
                            {contributions.slice(0, 6).map((item) => (
                              <li key={item.feature_index}>
                                {item.display_name}: {item.shap_contribution > 0 ? "+" : ""}{item.shap_contribution.toFixed(3)}
                              </li>
                            ))}
                          </ul>
                        ) : <p className="mt-1">No non-zero feature contributions were returned.</p>}
                      </div>
                      {(suggestion.evidence_provenance.source_evidence_ids.length > 0 ||
                        suggestion.evidence_provenance.source_event_ids.length > 0) && (
                        <div className="mt-3 text-ink-700">
                          <div className="font-semibold">Available source references</div>
                          {suggestion.evidence_provenance.source_evidence_ids.length > 0 && (
                            <p className="mt-1">Evidence: {suggestion.evidence_provenance.source_evidence_ids.map(compactRef).join(", ")}</p>
                          )}
                          {suggestion.evidence_provenance.source_event_ids.length > 0 && (
                            <p className="mt-1">Events: {suggestion.evidence_provenance.source_event_ids.map(compactRef).join(", ")}</p>
                          )}
                        </div>
                      )}
                      <div className="mt-4 border-t border-[#DCE6E0] pt-3">
                        <div className="font-semibold text-ink-900">
                          Current disposition: {currentDisposition?.disposition.replace("_", " ") ?? "Not yet reviewed"}
                        </div>
                        <p className="mt-1 text-ink-700">
                          This is an investigator assessment of lead usefulness. It does not confirm a relationship or attribute conduct.
                        </p>
                        <div className="mt-3 grid gap-3 sm:grid-cols-[220px_1fr]">
                          <label className="text-ink-800">
                            Disposition
                            <select
                              value={leadDispositionSelections[suggestion.lead_fingerprint] ?? currentDisposition?.disposition ?? "investigating"}
                              onChange={(event) => setLeadDispositionSelections((values) => ({
                                ...values,
                                [suggestion.lead_fingerprint]: event.target.value as LeadDisposition,
                              }))}
                              className="mt-1 w-full rounded-lg border border-[#C9D8CF] bg-white px-3 py-2"
                            >
                              <option value="investigating">Investigating</option>
                              <option value="useful">Useful</option>
                              <option value="not_actionable">Not actionable</option>
                              <option value="deferred">Deferred</option>
                            </select>
                          </label>
                          <label className="text-ink-800">
                            Optional rationale
                            <textarea
                              maxLength={4000}
                              rows={2}
                              value={leadRationales[suggestion.lead_fingerprint] ?? ""}
                              onChange={(event) => setLeadRationales((values) => ({
                                ...values,
                                [suggestion.lead_fingerprint]: event.target.value,
                              }))}
                              className="mt-1 w-full rounded-lg border border-[#C9D8CF] bg-white px-3 py-2"
                              placeholder="Record why this lead is useful, deferred, or not actionable."
                            />
                          </label>
                        </div>
                        <button
                          type="button"
                          disabled={leadReviewSubmitting === suggestion.lead_fingerprint || !leadRankingSuggestions.model_artifact_sha256}
                          onClick={() => void handleLeadDisposition(suggestion)}
                          className="mt-3 rounded-lg bg-forest-900 px-3 py-2 font-semibold text-white disabled:cursor-not-allowed disabled:opacity-50"
                        >
                          {leadReviewSubmitting === suggestion.lead_fingerprint ? "Saving disposition…" : "Save investigator disposition"}
                        </button>
                        {leadReviewLoading ? (
                          <p className="mt-3 text-ink-600">Loading disposition history…</p>
                        ) : reviewEvents.length > 0 ? (
                          <div className="mt-4">
                            <div className="font-semibold text-ink-900">Previous disposition history</div>
                            <ol className="mt-2 space-y-2">
                              {reviewEvents.map((event) => (
                                <li key={event.id} className="rounded-lg bg-forest-50 p-3 text-ink-700">
                                  <div className="font-semibold">
                                    {event.disposition.replace("_", " ")} · {new Date(event.created_at).toLocaleString()}
                                  </div>
                                  <div className="mt-1">Investigator {event.investigator_user_id}</div>
                                  {event.rationale && <p className="mt-1">{event.rationale}</p>}
                                  <div className="mt-1 text-[10px]">Model score {(event.model_score * 100).toFixed(1)}% · artifact {event.model_artifact_sha256.slice(0, 12)}…</div>
                                </li>
                              ))}
                            </ol>
                          </div>
                        ) : null}
                      </div>
                    </article>
                  );
                })}
              </div>
            )}
          </section>
        )}

        {tab === "unified-intelligence" && (
          <section className="space-y-4" aria-label="Unified model intelligence suggestions">
            <div className="rounded-2xl border border-amber-300 bg-amber-50 p-4 text-xs text-amber-950 shadow-card">
              <div className="font-bold">Unified model suggestions · investigator review required</div>
              <p className="mt-1">
                Fusion combines model scores to help prioritize review. Agreement or disagreement between models is not proof of identity,
                a relationship, or guilt. Every item remains an unverified investigative lead.
              </p>
              {unifiedSuggestions && (
                <p className="mt-2">
                  Fusion weights: FlowSAGE {unifiedSuggestions.fusion_weights.flow_sage.toFixed(2)} · Lead ranker {unifiedSuggestions.fusion_weights.lead_ranking.toFixed(2)}
                  {unifiedSuggestions.graph_snapshots_match !== null && ` · Graph snapshots ${unifiedSuggestions.graph_snapshots_match ? "match" : "differ"}`}
                </p>
              )}
            </div>
            {unifiedLoading ? (
              <div className="rounded-2xl border border-[#DCE6E0] bg-white p-6 text-sm text-ink-600 shadow-card">
                Loading unified intelligence suggestions…
              </div>
            ) : unifiedError ? (
              <ErrorAlert message={unifiedError} />
            ) : !unifiedSuggestions?.available ? (
              <EmptyState
                title="Unified intelligence models unavailable"
                description={[
                  unifiedSuggestions?.flow_sage.message,
                  unifiedSuggestions?.lead_ranking.message,
                ].filter(Boolean).join(" ") || "Neither local model could provide suggestions."}
              />
            ) : unifiedSuggestions.suggestions.length === 0 ? (
              <EmptyState
                title="No unified suggestions for this case"
                description="The available models returned no eligible candidate leads."
              />
            ) : (
              <div className="space-y-3">
                {(!unifiedSuggestions.flow_sage.available || !unifiedSuggestions.lead_ranking.available) && (
                  <div className="rounded-xl border border-amber-300 bg-amber-50 p-3 text-xs text-amber-950">
                    Partial results: {unifiedSuggestions.flow_sage.available ? "FlowSAGE" : "FlowSAGE unavailable"} · {unifiedSuggestions.lead_ranking.available ? "Lead ranker" : "Lead ranker unavailable"}.
                    {unifiedSuggestions.flow_sage.message && ` ${unifiedSuggestions.flow_sage.message}`}
                    {unifiedSuggestions.lead_ranking.message && ` ${unifiedSuggestions.lead_ranking.message}`}
                  </div>
                )}
                {unifiedSuggestions.suggestions.map((lead, index) => {
                  const compact = (value: string) => {
                    const parts = value.split(":");
                    return (parts[parts.length - 1] || value).slice(-8);
                  };
                  const rankingExplanation = lead.lead_ranking_explanation;
                  const shap = rankingExplanation
                    ? [...rankingExplanation.positive_contributions, ...rankingExplanation.negative_contributions]
                        .sort((a, b) => Math.abs(b.shap_contribution) - Math.abs(a.shap_contribution)).slice(0, 5)
                    : [];
                  return (
                    <article key={lead.lead_fingerprint} className="rounded-2xl border border-[#DCE6E0] bg-white p-4 text-xs shadow-card">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <h3 className="font-bold text-forest-900">UNVERIFIED INVESTIGATIVE LEAD · {index + 1}</h3>
                        <span className="rounded-full bg-forest-100 px-2.5 py-1 font-bold text-forest-800">Combined priority {(lead.fused_score * 100).toFixed(1)}%</span>
                      </div>
                      <div className="mt-3 rounded-xl bg-forest-50 p-3 text-ink-800">
                        {lead.source.entity_type ?? "Entity"} …{compact(lead.source.node_id)} ↔ {lead.target.entity_type ?? "Entity"} …{compact(lead.target.node_id)}
                      </div>
                      <div className="mt-3 grid gap-2 sm:grid-cols-2">
                        <div className="rounded-xl border border-[#DCE6E0] p-3">
                          <div className="font-semibold">FlowSAGE score</div>
                          <div className="mt-1">{lead.flow_sage_score === null ? "Candidate not returned by FlowSAGE" : `${(lead.flow_sage_score * 100).toFixed(1)}%`}</div>
                          {lead.flow_sage_explanation && <p className="mt-2 text-ink-700">{lead.flow_sage_explanation}</p>}
                        </div>
                        <div className="rounded-xl border border-[#DCE6E0] p-3">
                          <div className="font-semibold">LightGBM lead-ranking score</div>
                          <div className="mt-1">{lead.lead_ranking_score === null ? "Candidate not returned by lead ranker" : `${(lead.lead_ranking_score * 100).toFixed(1)}%`}</div>
                          {rankingExplanation && <p className="mt-2 text-ink-700">SHAP contributions ({rankingExplanation.contribution_space})</p>}
                          {shap.length > 0 && (
                            <ul className="mt-1 list-inside list-disc text-ink-700">
                              {shap.map((item) => <li key={item.feature_index}>{item.display_name}: {item.shap_contribution > 0 ? "+" : ""}{item.shap_contribution.toFixed(3)}</li>)}
                            </ul>
                          )}
                        </div>
                      </div>
                      <div className="mt-3 rounded-xl bg-slate-50 p-3">
                        <span className="font-semibold">Model comparison: {lead.agreement_status.replace("_", " ")}</span>
                        <p className="mt-1 text-ink-700">This comparison describes model outputs only; it does not validate a real-world relationship.</p>
                      </div>
                      {(lead.evidence_provenance.source_event_ids.length > 0 || lead.evidence_provenance.source_evidence_ids.length > 0) && (
                        <div className="mt-3 text-ink-700">
                          <div className="font-semibold">Combined source provenance</div>
                          {lead.evidence_provenance.source_event_ids.length > 0 && <p className="mt-1">Events: {lead.evidence_provenance.source_event_ids.map(compact).join(", ")}</p>}
                          {lead.evidence_provenance.source_evidence_ids.length > 0 && <p className="mt-1">Evidence: {lead.evidence_provenance.source_evidence_ids.map(compact).join(", ")}</p>}
                        </div>
                      )}
                      <div className="mt-3 space-y-1 break-all text-[10px] text-ink-600">
                        {unifiedSuggestions.flow_sage.graph_snapshot_ref && <p>FlowSAGE graph snapshot: {unifiedSuggestions.flow_sage.graph_snapshot_ref}</p>}
                        {unifiedSuggestions.lead_ranking.graph_snapshot_ref && <p>Lead-ranker graph snapshot: {unifiedSuggestions.lead_ranking.graph_snapshot_ref}</p>}
                      </div>
                    </article>
                  );
                })}
              </div>
            )}
          </section>
        )}

        {tab === "advisory-modules" && (
          <section className="space-y-5" aria-label="Behaviour shift and investigative gap advisory modules">
            <div className="rounded-2xl border border-amber-300 bg-amber-50 p-4 text-xs text-amber-950">
              These read-only recommendations describe observed data and possible coverage gaps. They do not establish criminal activity or modify evidence, relationships, APCI claims, or case state. Review each suggestion with its source records.
            </div>
            {advisoryLoading && <p className="rounded-xl border border-[#DCE6E0] bg-white p-4 text-sm">Loading case advisory modules…</p>}
            {advisoryError && <ErrorAlert message={advisoryError} />}
            {behaviourShift && <div className="rounded-2xl border border-[#DCE6E0] bg-white p-4 shadow-card">
              <h2 className="font-bold text-forest-900">M3 · Behaviour Shift</h2>
              <p className="mt-1 text-xs text-ink-600">{behaviourShift.observations} observations · {behaviourShift.timed_observations} timed · {behaviourShift.untimed_observations} untimed · {behaviourShift.model_version}</p>
              {behaviourShift.suggestions.length === 0 ? <p className="mt-3 text-sm text-ink-600">No significant shifts met the minimum baseline threshold in the available records.</p> : <div className="mt-3 space-y-3">{behaviourShift.suggestions.map((item) => <article key={item.subject_ref} className="rounded-xl border border-[#DCE6E0] p-3 text-xs">
                <div className="font-bold">{item.severity} · {item.subject_ref}</div>
                {item.indicators.map((indicator, index) => <p key={`${indicator.kind}-${index}`} className="mt-2"><strong>{indicator.kind.replace(/_/g, " ")}</strong> · {indicator.explanation}</p>)}
                <p className="mt-2 break-all text-ink-600">Events: {item.source_event_ids.join(", ") || "none"} · Evidence: {item.source_evidence_ids.join(", ") || "none"}</p>
                {item.timestamps.length > 0 && <p className="mt-1">Recent timestamps: {item.timestamps.slice(0, 8).join(", ")}</p>}
                {item.limitations.map((note) => <p key={note} className="mt-1 text-ink-600">{note}</p>)}
              </article>)}</div>}
            </div>}
            {gapPredictions && <div className="rounded-2xl border border-[#DCE6E0] bg-white p-4 shadow-card">
              <h2 className="font-bold text-forest-900">M4 · Gap Predictor</h2>
              <p className="mt-1 text-xs text-ink-600">{gapPredictions.evidence_count} evidence records · {gapPredictions.event_count} events · {gapPredictions.model_version}</p>
              {gapPredictions.suggestions.length === 0 ? <p className="mt-3 text-sm text-ink-600">No coverage gaps were identified from the available case records.</p> : <div className="mt-3 space-y-3">{gapPredictions.suggestions.map((item, index) => <article key={`${item.gap_type}-${index}`} className="rounded-xl border border-[#DCE6E0] p-3 text-xs">
                <div className="font-bold">{item.priority} · {item.status.replace(/_/g, " ")} · {item.title}</div><p className="mt-2">{item.why_it_matters}</p>
                <p className="mt-2 break-all text-ink-600">Source evidence: {item.source_evidence_ids.join(", ") || "none"} · events: {item.source_event_ids.join(", ") || "none"} · entities: {item.entity_refs.join(", ") || "none"}</p>
              </article>)}</div>}
              {gapPredictions.limitations.map((note) => <p key={note} className="mt-2 text-xs text-ink-600">{note}</p>)}
            </div>}
          </section>
        )}
        {tab === "comparison" && id && <AIExplanationComparison caseId={id} />}
      </div>
    </PortalLayout>
  );
}
