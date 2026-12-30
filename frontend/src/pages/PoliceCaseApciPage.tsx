import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ArrowLeft, Play, RefreshCw, ShieldCheck, Sparkles } from "lucide-react";
import {
  ApiError,
  apiRequest,
  AuvEvaluationData,
  ClaimAssumptionData,
  ClaimDetailData,
  ClaimSummaryData,
  RobustnessClass,
  UnifiedIntelligenceSuggestionsData,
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

const ROBUST_BADGE: Record<RobustnessClass, string> = {
  ROBUST: "border-emerald-200 bg-forest-100 text-forest-900",
  FRAGILE: "border-amber-200 bg-amber-50 text-amber-900",
  BLOCKED: "border-rose-200 bg-rose-50 text-rose-900",
};

export function PoliceCaseApciPage() {
  const { id } = useParams<{ id: string }>();
  const [claims, setClaims] = useState<ClaimSummaryData[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<ClaimDetailData | null>(null);
  const [auvList, setAuvList] = useState<AuvEvaluationData[]>([]);
  const [rationale, setRationale] = useState("Verified against documentary record.");
  const [error, setError] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [generating, setGenerating] = useState(false);
  const [unifiedLeads, setUnifiedLeads] = useState<UnifiedIntelligenceSuggestionsData | null>(null);
  const [leadsLoading, setLeadsLoading] = useState(false);
  const [leadsError, setLeadsError] = useState<string | null>(null);
  const [selectedLeadFingerprint, setSelectedLeadFingerprint] = useState<string | null>(null);

  const loadClaimsAndAuv = useCallback(async () => {
    if (!id) return;
    try {
      const [c, a] = await Promise.all([
        apiRequest<ClaimSummaryData[]>(`/police/cases/${id}/apci/claims`),
        apiRequest<AuvEvaluationData[]>(`/police/cases/${id}/apci/auv`),
      ]);
      setClaims(c);
      setAuvList(a);
      if (c.length > 0 && !selectedId) {
        setSelectedId(c[0].id);
      }
      setError(null);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load APCI claims.");
    }
  }, [id, selectedId]);

  const loadDetail = useCallback(async (cid: string) => {
    const d = await apiRequest<ClaimDetailData>(`/police/apci/claims/${cid}`);
    setDetail(d);
  }, []);

  useEffect(() => {
    void loadClaimsAndAuv();
  }, [loadClaimsAndAuv]);

  useEffect(() => {
    if (selectedId) {
      void loadDetail(selectedId);
    }
  }, [selectedId, loadDetail]);

  useEffect(() => {
    if (!id) return;
    let active = true;
    setLeadsLoading(true);
    setLeadsError(null);
    apiRequest<UnifiedIntelligenceSuggestionsData>(
      `/police/cases/${id}/intelligence/unified-suggestions?top_k=20`
    )
      .then((result) => {
        if (active) {
          setUnifiedLeads(result);
          setSelectedLeadFingerprint(result.suggestions[0]?.lead_fingerprint ?? null);
        }
      })
      .catch((err) => {
        if (active) {
          setLeadsError(err instanceof ApiError ? err.message : "Could not load unverified leads.");
          setUnifiedLeads(null);
        }
      })
      .finally(() => {
        if (active) setLeadsLoading(false);
      });
    return () => { active = false; };
  }, [id]);

  const selectedLead = unifiedLeads?.suggestions.find(
    (lead) => lead.lead_fingerprint === selectedLeadFingerprint
  );

  const handleGenerate = async () => {
    if (!id) return;
    setGenerating(true);
    setError(null);
    setFeedback(null);
    try {
      await apiRequest(`/police/cases/${id}/intelligence/run-all`, {
        method: "POST",
        body: JSON.stringify({}),
      });
      const created = await apiRequest<ClaimSummaryData[]>(
        `/police/cases/${id}/apci/generate-claims`,
        { method: "POST" }
      );
      await apiRequest(`/police/cases/${id}/apci/auv`, { method: "POST" });
      setFeedback(
        `Ran Intelligence Engine, generated ${created.length} Proof-Carrying Claim(s), and updated AUV rankings.`
      );
      setSelectedId(created[0]?.id ?? null);
      await loadClaimsAndAuv();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Claim generation failed.");
    } finally {
      setGenerating(false);
    }
  };

  const handleAssumptionUpdate = async (
    assumptionId: string,
    status: ClaimAssumptionData["status"]
  ) => {
    setError(null);
    try {
      const updated = await apiRequest<ClaimDetailData>(
        `/police/apci/assumptions/${assumptionId}`,
        {
          method: "PATCH",
          body: JSON.stringify({ status, rationale }),
        }
      );
      setDetail(updated);
      await apiRequest(`/police/cases/${id}/apci/auv`, { method: "POST" });
      await loadClaimsAndAuv();
      setFeedback(
        `Assumption updated to ${status}; claim selectively reassessed (v${updated.current_version}).`
      );
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Assumption update failed.");
    }
  };

  const handleVerify = async (claimId: string) => {
    const res = await apiRequest<{ verification_passed: boolean; output_hash: string }>(
      `/police/apci/claims/${claimId}/verify`,
      { method: "POST" }
    );
    setFeedback(
      `Verification ${res.verification_passed ? "PASSED" : "FAILED"} (hash ${res.output_hash.slice(0, 16)}...).`
    );
    await loadDetail(claimId);
  };

  return (
    <PortalLayout
      portalTitle="APCI Reasoning Workbench"
      portalSubtitle="Assumption-Aware, Proof-Carrying Claims & AUV"
    >
      <div className="space-y-6">
        <PageHeader
          title="APCI Claim Verification & AUV"
          description="Check whether investigative findings are ROBUST, FRAGILE, or BLOCKED, review assumptions, and prioritise what evidence to request next."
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
                disabled={generating}
                onClick={handleGenerate}
                className="inline-flex items-center gap-2 rounded-xl bg-forest-700 px-4 py-2 text-xs font-semibold text-white hover:bg-forest-900 disabled:opacity-50"
              >
                <Play className="h-3.5 w-3.5" />
                {generating ? "Generating Claims..." : "Generate Proof-Carrying Claims & AUV"}
              </button>
            </>
          }
        />

        {id && (
          <CaseProgressTracker caseId={id} activeStep="apci" claimsCount={claims.length} />
        )}

        {error && <ErrorAlert message={error} />}
        {feedback && <SuccessAlert message={feedback} />}

        <section className="rounded-2xl border border-amber-300 bg-amber-50 p-5 shadow-card" aria-label="Unverified model leads for manual APCI review">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h2 className="text-sm font-bold text-amber-950">Unverified intelligence leads · manual review only</h2>
              <p className="mt-1 max-w-3xl text-xs leading-relaxed text-amber-950">
                Model suggestions can help you locate source material. They do not establish identity, a relationship, guilt, or evidence authenticity, and they are not automatically added to APCI claims. Review source records and make each verification or disposition decision yourself.
              </p>
            </div>
            <Link to={`/police/cases/${id}/intelligence`} className="text-xs font-semibold text-forest-800 underline underline-offset-2">
              Open intelligence and disposition ledger
            </Link>
          </div>
          {leadsLoading ? (
            <p className="mt-3 text-xs text-amber-950">Loading model suggestions…</p>
          ) : leadsError ? (
            <p role="alert" className="mt-3 text-xs text-rose-800">Model suggestions unavailable: {leadsError}. APCI verification remains available.</p>
          ) : !unifiedLeads?.available ? (
            <p className="mt-3 text-xs text-amber-950">Model suggestions are unavailable for this case. APCI claims and evidence verification remain available.</p>
          ) : unifiedLeads.suggestions.length === 0 ? (
            <p className="mt-3 text-xs text-amber-950">No model leads are currently available. You can continue reviewing existing claims and source evidence.</p>
          ) : (
            <div className="mt-4 grid gap-4 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.35fr)]">
              <div className="max-h-80 space-y-2 overflow-y-auto" aria-label="Select a lead for source review">
                {unifiedLeads.suggestions.map((lead, index) => (
                  <button
                    key={lead.lead_fingerprint}
                    type="button"
                    onClick={() => setSelectedLeadFingerprint(lead.lead_fingerprint)}
                    aria-pressed={selectedLeadFingerprint === lead.lead_fingerprint}
                    className={`w-full rounded-xl border p-3 text-left text-xs ${selectedLeadFingerprint === lead.lead_fingerprint ? "border-forest-700 bg-white" : "border-amber-200 bg-amber-50/70 hover:bg-white"}`}
                  >
                    <span className="font-bold">UNVERIFIED INVESTIGATIVE LEAD · {index + 1}</span>
                    <span className="mt-1 block">Combined priority {(lead.fused_score * 100).toFixed(1)}% · {lead.agreement_status.replace(/_/g, " ")}</span>
                  </button>
                ))}
              </div>
              {selectedLead && (
                <div className="rounded-xl border border-amber-200 bg-white p-4 text-xs text-ink-800">
                  <h3 className="font-bold text-forest-900">Selected unverified lead · source review context</h3>
                  <p className="mt-1 break-all font-mono text-[10px]">{selectedLead.lead_fingerprint}</p>
                  <p className="mt-2">{selectedLead.source.entity_type ?? "Entity"} ({selectedLead.source.node_id}) ↔ {selectedLead.target.entity_type ?? "Entity"} ({selectedLead.target.node_id})</p>
                  <div className="mt-2 grid gap-2 sm:grid-cols-3">
                    <p>Combined priority: <strong>{(selectedLead.fused_score * 100).toFixed(1)}%</strong></p>
                    <p>FlowSAGE: <strong>{selectedLead.flow_sage_score === null ? "unavailable" : `${(selectedLead.flow_sage_score * 100).toFixed(1)}%`}</strong>{selectedLead.flow_sage_explanation ? ` · ${selectedLead.flow_sage_explanation}` : ""}</p>
                    <p>Lead ranker: <strong>{selectedLead.lead_ranking_score === null ? "unavailable" : `${(selectedLead.lead_ranking_score * 100).toFixed(1)}%`}</strong></p>
                  </div>
                  {selectedLead.lead_ranking_explanation && (
                    <p className="mt-2 text-ink-600">LightGBM explanation: {[
                      ...selectedLead.lead_ranking_explanation.positive_contributions,
                      ...selectedLead.lead_ranking_explanation.negative_contributions,
                    ].sort((a, b) => Math.abs(b.shap_contribution) - Math.abs(a.shap_contribution)).slice(0, 4).map((item) => `${item.display_name} ${item.shap_contribution > 0 ? "+" : ""}${item.shap_contribution.toFixed(3)}`).join(" · ") || "No feature contributions returned."}</p>
                  )}
                  <p className="mt-2 break-all text-[10px] text-ink-600">
                    Model versions: FlowSAGE {unifiedLeads.flow_sage.model_version ?? "unavailable"} (schema {unifiedLeads.flow_sage.feature_schema_version ?? "unavailable"}) · LightGBM {unifiedLeads.lead_ranking.model_version ?? "unavailable"} (schema {unifiedLeads.lead_ranking.feature_schema_version ?? "unavailable"}, artifact {unifiedLeads.lead_ranking.model_artifact_sha256?.slice(0, 16) ?? "unavailable"})
                  </p>
                  <div className="mt-3 border-t border-[#DCE6E0] pt-3">
                    <h4 className="font-semibold">Supporting source references</h4>
                    {selectedLead.evidence_provenance.source_evidence_ids.length ? (
                      <ul className="mt-1 space-y-1">
                        {selectedLead.evidence_provenance.source_evidence_ids.map((evidenceId) => (
                          <li key={evidenceId}>
                            <Link className="font-mono text-forest-800 underline" to={`/police/evidence/${evidenceId}`}>Review evidence record {evidenceId}</Link>
                          </li>
                        ))}
                      </ul>
                    ) : <p className="mt-1 text-amber-800">No evidence record references were returned for this lead.</p>}
                    {selectedLead.evidence_provenance.source_event_ids.length > 0 && (
                      <p className="mt-2 break-all">Source event references: {selectedLead.evidence_provenance.source_event_ids.join(", ")}</p>
                    )}
                  </div>
                  <p className="mt-3 break-all text-[10px] text-ink-500">Graph snapshots: FlowSAGE {unifiedLeads.flow_sage.graph_snapshot_ref ?? "unavailable"} · Lead ranker {unifiedLeads.lead_ranking.graph_snapshot_ref ?? "unavailable"}</p>
                  <p className="mt-2 font-semibold text-amber-900">Use the evidence record and chain-of-custody view to assess sources independently. Selecting a lead here changes only this view.</p>
                </div>
              )}
            </div>
          )}
        </section>

        {/* AUV Prioritisation Board */}
        <div className="rounded-2xl border border-[#DCE6E0] bg-white p-6 shadow-card">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <h2 className="flex items-center gap-2 text-sm font-bold text-ink-900">
              <Sparkles className="h-4 w-4 text-amber-600" />
              What Evidence Should We Request Next? (AUV Ranking)
              <InfoTooltip text="Assumption Unlock Value (AUV) is a heuristic prioritisation score showing which missing evidence resolves the most fragile claims—not a probability of guilt." />
            </h2>
            <span className="text-[11px] text-ink-500">
              Heuristic prioritisation score (not probability of guilt)
            </span>
          </div>
          {auvList.length === 0 ? (
            <p className="text-xs text-ink-500">
              Click "Generate Proof-Carrying Claims &amp; AUV" to rank missing evidence requests.
            </p>
          ) : (
            <div className="grid gap-3 md:grid-cols-2">
              {auvList.map((a) => (
                <div
                  key={a.id}
                  className="rounded-xl border border-[#DCE6E0] bg-forest-50/70 p-3.5 text-xs"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-bold text-ink-900">{a.request_title}</span>
                    <span className="rounded-full bg-amber-100 px-2.5 py-0.5 font-mono text-[11px] font-bold text-amber-900">
                      AUV {a.auv_score} • {a.priority}
                    </span>
                  </div>
                  <p className="mt-1 font-medium text-forest-700">{a.suggested_evidence_request}</p>
                  <p className="mt-1 text-[11px] text-ink-500">{a.explanation}</p>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Claims Dashboard & Detail */}
        {claims.length === 0 ? (
          <EmptyState
            title="No APCI claims generated yet"
            description="Generate Proof-Carrying Claims above after parsing evidence and running intelligence."
          />
        ) : (
          <div className="grid gap-6 lg:grid-cols-3">
            <div className="space-y-2 rounded-2xl border border-[#DCE6E0] bg-white p-4 shadow-card">
              <h3 className="mb-2 text-sm font-bold text-ink-900">Claims ({claims.length})</h3>
              {claims.map((c) => (
                <button
                  key={c.id}
                  type="button"
                  onClick={() => setSelectedId(c.id)}
                  className={`w-full rounded-xl border p-3 text-left text-xs transition ${
                    selectedId === c.id
                      ? "border-forest-700 bg-forest-100/80 shadow-sm"
                      : "border-[#DCE6E0] bg-forest-50/50 hover:border-forest-500/50"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span
                      className={`rounded-full border px-2 py-0.5 text-[10px] font-bold ${ROBUST_BADGE[c.robustness]}`}
                    >
                      {c.robustness}
                    </span>
                    <span className="text-[10px] text-ink-500">v{c.current_version}</span>
                  </div>
                  <div className="mt-1.5 font-semibold text-ink-900">{c.title}</div>
                </button>
              ))}
            </div>

            {detail && (
              <div className="space-y-5 lg:col-span-2">
                <div className="rounded-2xl border border-[#DCE6E0] bg-white p-6 shadow-card">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div className="flex items-center gap-2">
                      <span
                        className={`rounded-full border px-3 py-0.5 text-xs font-bold ${ROBUST_BADGE[detail.robustness]}`}
                      >
                        {detail.robustness}
                      </span>
                      <span className="text-xs text-ink-500">
                        {detail.claim_type} • {detail.claim_category} • v{detail.current_version}
                      </span>
                    </div>
                    <button
                      type="button"
                      onClick={() => handleVerify(detail.id)}
                      className="inline-flex items-center gap-1.5 rounded-xl bg-forest-700 px-3.5 py-2 text-xs font-semibold text-white hover:bg-forest-900"
                    >
                      <ShieldCheck className="h-3.5 w-3.5" />
                      Verify Proof &amp; Hashes
                    </button>
                  </div>

                  <h3 className="mt-3 text-base font-bold text-ink-900">{detail.title}</h3>
                  <p className="mt-2 text-xs leading-relaxed text-ink-700">
                    {detail.claim_statement}
                  </p>
                  <p className="mt-2 text-xs font-medium text-amber-800">
                    {detail.robustness_explanation}
                  </p>

                  <div className="mt-4 rounded-xl border border-emerald-200 bg-forest-100 p-3.5 text-xs">
                    <div className="font-bold text-forest-900">
                      Semantic Ceiling (Maximum Permissible Conclusion)
                    </div>
                    <p className="mt-1 text-ink-900">{detail.semantic_ceiling_statement}</p>
                  </div>
                </div>

                {/* Evidence Proof */}
                <div className="rounded-2xl border border-[#DCE6E0] bg-white p-5 text-xs shadow-card">
                  <h4 className="mb-2.5 font-bold text-ink-900">
                    1. Source Evidence Proof ({detail.evidence_links.length})
                  </h4>
                  {detail.evidence_links.map((l) => (
                    <div
                      key={l.id}
                      className="mb-1.5 rounded-xl border border-[#DCE6E0] bg-forest-50 p-2.5"
                    >
                      <span className="font-medium text-forest-900">{l.provenance_note}</span> •
                      SHA-256:{" "}
                      <span className="font-mono text-ink-500">
                        {l.evidence_sha256.slice(0, 20)}...
                      </span>
                    </div>
                  ))}
                </div>

                {/* Assumption Ledger */}
                <div className="rounded-2xl border border-[#DCE6E0] bg-white p-5 text-xs shadow-card">
                  <h4 className="mb-2.5 font-bold text-ink-900">
                    2. Assumption Ledger ({detail.assumptions.length})
                  </h4>
                  <input
                    type="text"
                    value={rationale}
                    onChange={(e) => setRationale(e.target.value)}
                    placeholder="Rationale for assumption status change..."
                    className="mb-3 w-full rounded-xl border border-[#DCE6E0] bg-forest-50 px-3 py-2 text-xs text-ink-900 outline-none focus:border-forest-700"
                  />
                  {detail.assumptions.map((a) => (
                    <div
                      key={a.id}
                      className="mb-2 rounded-xl border border-[#DCE6E0] bg-forest-50/70 p-3.5"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="font-semibold text-ink-900">{a.description}</span>
                        <select
                          value={a.status}
                          onChange={(e) =>
                            handleAssumptionUpdate(
                              a.id,
                              e.target.value as ClaimAssumptionData["status"]
                            )
                          }
                          className="rounded-lg border border-[#DCE6E0] bg-white px-2.5 py-1 text-[11px] font-semibold text-forest-700"
                        >
                          <option value="UNRESOLVED">UNRESOLVED</option>
                          <option value="SUPPORTED">SUPPORTED</option>
                          <option value="REJECTED">REJECTED</option>
                          <option value="NOT_APPLICABLE">NOT_APPLICABLE</option>
                        </select>
                      </div>
                      <p className="mt-1 text-ink-500">If false: {a.impact_if_false}</p>
                      <p className="mt-0.5 text-ink-500">
                        To resolve: {a.evidence_needed_to_resolve}
                      </p>
                    </div>
                  ))}
                </div>

                {/* Interpretation Sweep & Counter-Evidence */}
                <div className="grid gap-4 md:grid-cols-2">
                  <div className="rounded-2xl border border-[#DCE6E0] bg-white p-5 text-xs shadow-card">
                    <h4 className="mb-2.5 flex items-center gap-1.5 font-bold text-ink-900">
                      <RefreshCw className="h-3.5 w-3.5 text-forest-700" />
                      3. Latest Interpretation Sweep
                    </h4>
                    {detail.sweeps.length > 0 && (
                      <div className="space-y-2">
                        {detail.sweeps[detail.sweeps.length - 1].scenarios.map((s) => (
                          <div
                            key={s.id}
                            className="rounded-xl border border-[#DCE6E0] bg-forest-50 p-3"
                          >
                            <div className="flex items-center justify-between">
                              <span className="font-mono font-semibold text-forest-900">
                                {s.scenario_key}
                              </span>
                              <span
                                className={`font-bold ${
                                  s.claim_survives ? "text-forest-700" : "text-rose-700"
                                }`}
                              >
                                {s.claim_survives ? "SURVIVES" : "FAILS"}
                              </span>
                            </div>
                            <p className="mt-1 text-ink-700">{s.outcome_summary}</p>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>

                  <div className="rounded-2xl border border-rose-200 bg-white p-5 text-xs shadow-card">
                    <h4 className="mb-2.5 font-bold text-rose-800">
                      4. Counter-Evidence &amp; Version History
                    </h4>
                    {detail.counter_evidence.map((ce) => (
                      <div
                        key={ce.id}
                        className="mb-2 rounded-xl border border-rose-100 bg-rose-50/70 p-3"
                      >
                        <div className="font-bold text-amber-900">{ce.title}</div>
                        <p className="mt-0.5 text-ink-700">{ce.description}</p>
                      </div>
                    ))}
                    <div className="mt-3 border-t border-[#EAF0EC] pt-2.5 text-[11px] text-ink-500">
                      Versions:{" "}
                      {detail.versions
                        .map((v) => `v${v.version_number} (${v.robustness})`)
                        .join(" → ")}
                    </div>
                  </div>
                </div>
              </div>
            )}
          </div>
        )}
      </div>
    </PortalLayout>
  );
}
