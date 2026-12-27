import React, { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import {
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  Layers,
  Play,
  RefreshCw,
  RotateCcw,
} from "lucide-react";
import {
  ApiError,
  apiRequest,
  CoverageManifestData,
  DuplicateCandidateData,
  EvidenceDetailData,
  MappingPreviewData,
  NormalizedEventData,
  PARSER_TYPES,
  ParserType,
  ProcessingRunData,
  RejectedRowData,
} from "../api/client";
import { ErrorAlert, InfoTooltip, PageHeader, SuccessAlert } from "../components/UiPrimitives";
import { PortalLayout } from "../layouts/PortalLayout";

const TIMEZONE_OPTIONS = [
  { value: "", label: "Auto-detect from source (flags uncertain if missing)" },
  { value: "Asia/Kolkata", label: "IST — India Standard Time (Asia/Kolkata, +05:30)" },
  { value: "UTC", label: "UTC — Coordinated Universal Time (+00:00)" },
];

const CURRENCY_OPTIONS = [
  { value: "", label: "Auto-detect from source (recommended)" },
  { value: "INR", label: "INR (₹) — Indian Rupee" },
  { value: "USD", label: "USD ($) — US Dollar" },
  { value: "EUR", label: "EUR (€) — Euro" },
  { value: "GBP", label: "GBP (£) — British Pound" },
];

export function PoliceEvidenceProcessingPage() {
  const { id } = useParams<{ id: string }>();
  const [evidence, setEvidence] = useState<EvidenceDetailData | null>(null);
  const [parserType, setParserType] = useState<ParserType>("CDR");
  const [parserInitialized, setParserInitialized] = useState(false);
  const [manualMapping, setManualMapping] = useState<Record<string, string>>({});
  const [defaultTz, setDefaultTz] = useState("");
  const [defaultCurrency, setDefaultCurrency] = useState("");
  const [preview, setPreview] = useState<MappingPreviewData | null>(null);
  const [previewLoading, setPreviewLoading] = useState(false);

  const [runs, setRuns] = useState<ProcessingRunData[]>([]);
  const [selectedRunId, setSelectedRunId] = useState<string | null>(null);
  const [events, setEvents] = useState<NormalizedEventData[]>([]);
  const [quarantine, setQuarantine] = useState<RejectedRowData[]>([]);
  const [duplicates, setDuplicates] = useState<DuplicateCandidateData[]>([]);
  const [coverage, setCoverage] = useState<CoverageManifestData | null>(null);

  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);

  const fetchMappingPreview = useCallback(
    async (pType: ParserType | null, customMap: Record<string, string> = {}) => {
      if (!id) return;
      setPreviewLoading(true);
      try {
        const res = await apiRequest<MappingPreviewData>(
          `/police/evidence/${id}/mapping-preview`,
          {
            method: "POST",
            body: JSON.stringify({ parser_type: pType, manual_mapping: customMap }),
          }
        );
        setPreview(res);
        setParserType(res.parser_type as ParserType);
        setManualMapping(res.proposed_mapping);
      } catch (err) {
        setPreview(null);
        setError(err instanceof ApiError ? err.message : "Could not inspect file headers.");
      } finally {
        setPreviewLoading(false);
      }
    },
    [id]
  );

  const loadRuns = useCallback(async () => {
    if (!id) return;
    const [ev, runList] = await Promise.all([
      apiRequest<EvidenceDetailData>(`/police/evidence/${id}`),
      apiRequest<ProcessingRunData[]>(`/police/evidence/${id}/processing-runs`),
    ]);
    setEvidence(ev);
    setRuns(runList);

    if (!parserInitialized) {
      setParserInitialized(true);
      void fetchMappingPreview(null, {});
    }
    if (runList.length > 0 && !selectedRunId) {
      setSelectedRunId(runList[0].id);
    }
  }, [id, parserInitialized, selectedRunId, fetchMappingPreview]);

  const loadRunArtifacts = useCallback(async (runId: string) => {
    try {
      const [evts, quar, dups, cov] = await Promise.all([
        apiRequest<NormalizedEventData[]>(`/police/processing-runs/${runId}/normalized-events`),
        apiRequest<RejectedRowData[]>(`/police/processing-runs/${runId}/quarantine`),
        apiRequest<DuplicateCandidateData[]>(`/police/processing-runs/${runId}/duplicates`),
        apiRequest<CoverageManifestData>(`/police/processing-runs/${runId}/coverage`).catch(
          () => null
        ),
      ]);
      setEvents(evts);
      setQuarantine(quar);
      setDuplicates(dups);
      setCoverage(cov);
    } catch {
      // Run may still be queued/failed
    }
  }, []);

  useEffect(() => {
    void loadRuns();
  }, [loadRuns]);

  useEffect(() => {
    if (selectedRunId) {
      void loadRunArtifacts(selectedRunId);
    }
  }, [selectedRunId, loadRunArtifacts]);

  const handleParserTypeChange = (nextType: ParserType) => {
    setParserType(nextType);
    setManualMapping({});
    setError(null);
    void fetchMappingPreview(nextType, {});
  };

  const handleManualFieldChange = (canonicalField: string, sourceHeader: string) => {
    const updated = { ...manualMapping };
    if (sourceHeader) {
      updated[canonicalField] = sourceHeader;
    } else {
      delete updated[canonicalField];
    }
    setManualMapping(updated);
    void fetchMappingPreview(parserType, updated);
  };

  const handleStartProcessing = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!id) return;
    setRunning(true);
    setError(null);
    setFeedback(null);
    try {
      const run = await apiRequest<ProcessingRunData>(`/police/evidence/${id}/process`, {
        method: "POST",
        body: JSON.stringify({
          parser_type: parserType,
          column_mapping: manualMapping,
          default_timezone: defaultTz || null,
          default_currency: defaultCurrency || null,
          run_synchronously: true,
        }),
      });
      if (run.status === "FAILED") {
        setError(run.error_message || "Processing run failed.");
      } else {
        setFeedback(`Processing run ${run.status} (${run.total_rows} rows read).`);
      }
      setSelectedRunId(run.id);
      await loadRuns();
      await loadRunArtifacts(run.id);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Processing failed.");
    } finally {
      setRunning(false);
    }
  };

  const handleRetryRun = async (runId: string) => {
    setError(null);
    setFeedback(null);
    try {
      const retried = await apiRequest<ProcessingRunData>(
        `/police/processing-runs/${runId}/retry?run_synchronously=true`,
        { method: "POST" }
      );
      setSelectedRunId(retried.id);
      setFeedback(`Retried run ${retried.status}.`);
      await loadRuns();
      await loadRunArtifacts(retried.id);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Retry failed.");
    }
  };

  const activeRun = runs.find((r) => r.id === selectedRunId) ?? null;

  return (
    <PortalLayout
      portalTitle="Evidence Processing"
      portalSubtitle="Deterministic Parsing, Normalisation & Coverage"
    >
      <div className="space-y-6">
        <PageHeader
          title={
            evidence
              ? `Process Evidence: ${evidence.evidence_number}`
              : "Evidence Parsing & Normalisation"
          }
          description="Inspect detected columns, confirm any unmapped fields, and extract structured records for analysis."
          actions={
            evidence && (
              <>
                <Link
                  to={`/police/evidence/${evidence.id}`}
                  className="inline-flex items-center gap-1.5 rounded-xl border border-[#DCE6E0] bg-white px-3.5 py-2 text-xs font-semibold text-ink-900 hover:bg-forest-50"
                >
                  <ArrowLeft className="h-3.5 w-3.5" />
                  Evidence Detail ({evidence.original_filename})
                </Link>
                <button
                  type="button"
                  onClick={() => void loadRuns()}
                  className="inline-flex items-center gap-1.5 rounded-xl border border-[#DCE6E0] bg-white px-3.5 py-2 text-xs font-semibold text-ink-900 hover:bg-forest-50"
                >
                  <RefreshCw className="h-3.5 w-3.5" />
                  Refresh Runs
                </button>
              </>
            )
          }
        />

        {error && <ErrorAlert message={error} />}
        {feedback && <SuccessAlert message={feedback} />}

        {/* Parser Configuration & Mapping Preview */}
        <div className="rounded-2xl border border-[#DCE6E0] bg-white p-6 shadow-card">
          <h2 className="mb-1 flex items-center gap-2 text-sm font-bold text-ink-900">
            <Layers className="h-4 w-4 text-forest-700" />
            1. Parser Selection &amp; Column Mapping
          </h2>
          {evidence && (
            <p className="mb-4 text-xs text-ink-500">
              Evidence Type: <span className="font-semibold text-ink-900">{evidence.evidence_type}</span>{" "}
              • Auto-selected parser:{" "}
              <span className="font-semibold text-forest-700">{parserType}</span>
            </p>
          )}

          <form onSubmit={handleStartProcessing} className="space-y-4">
            <div className="grid gap-3 sm:grid-cols-4">
              <div>
                <label className="mb-1 block text-xs font-medium text-ink-700">Parser Type</label>
                <select
                  value={parserType}
                  onChange={(e) => handleParserTypeChange(e.target.value as ParserType)}
                  className="w-full rounded-xl border border-[#DCE6E0] bg-forest-50 px-3 py-2 text-xs text-ink-900 outline-none focus:border-forest-700"
                >
                  {PARSER_TYPES.map((t) => (
                    <option key={t} value={t}>
                      {t}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="mb-1 flex items-center gap-1 text-xs font-medium text-ink-700">
                  Fallback Timezone
                  <InfoTooltip text="Used only if the file omits timezone offsets. Leave Auto-detect if unsure." />
                </label>
                <select
                  value={defaultTz}
                  onChange={(e) => setDefaultTz(e.target.value)}
                  className="w-full rounded-xl border border-[#DCE6E0] bg-forest-50 px-3 py-2 text-xs text-ink-900 outline-none focus:border-forest-700"
                >
                  {TIMEZONE_OPTIONS.map((opt) => (
                    <option key={opt.value} value={opt.value}>
                      {opt.label}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="mb-1 flex items-center gap-1 text-xs font-medium text-ink-700">
                  Fallback Currency
                  <InfoTooltip text="Used only when financial rows lack a currency symbol or code." />
                </label>
                <select
                  value={defaultCurrency}
                  onChange={(e) => setDefaultCurrency(e.target.value)}
                  className="w-full rounded-xl border border-[#DCE6E0] bg-forest-50 px-3 py-2 text-xs text-ink-900 outline-none focus:border-forest-700"
                >
                  {CURRENCY_OPTIONS.map((opt) => (
                    <option key={opt.value} value={opt.value}>
                      {opt.label}
                    </option>
                  ))}
                </select>
              </div>
              <div className="flex items-end gap-2">
                <button
                  type="button"
                  onClick={() => void fetchMappingPreview(parserType, manualMapping)}
                  className="w-full rounded-xl border border-[#DCE6E0] bg-white py-2 text-xs font-semibold text-ink-900 hover:bg-forest-50"
                >
                  {previewLoading ? "Scanning..." : "Re-scan"}
                </button>
                <button
                  type="submit"
                  disabled={running || (preview !== null && !preview.is_ready)}
                  className="inline-flex w-full items-center justify-center gap-1 rounded-xl bg-forest-700 py-2 text-xs font-semibold text-white hover:bg-forest-900 disabled:opacity-50"
                >
                  <Play className="h-3.5 w-3.5" />
                  {running ? "Parsing..." : "Run Parser"}
                </button>
              </div>
            </div>

            {preview && (
              <div className="rounded-xl border border-[#DCE6E0] bg-forest-50/70 p-4 text-xs">
                <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                  <span className="font-semibold text-ink-900">
                    Detected Format: <span className="text-forest-700">{preview.format_name}</span>
                  </span>
                  <span
                    className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                      preview.is_ready
                        ? "bg-forest-100 text-forest-700"
                        : "bg-amber-100 text-amber-800"
                    }`}
                  >
                    {preview.is_ready
                      ? "Mapping Ready — Click Run Parser"
                      : "Manual Mapping Required"}
                  </span>
                </div>
                {preview.requires_ocr_review && (
                  <div className="mb-3 rounded-xl border border-amber-200 bg-amber-50 p-3 text-amber-900">
                    Scanned PDF detected — requires manual OCR review. No data invented.
                  </div>
                )}

                {preview.missing_required_fields.length > 0 && (
                  <div className="mb-3 space-y-2 rounded-xl border border-amber-200 bg-amber-50/80 p-3.5">
                    <div className="font-semibold text-amber-900">
                      Map Missing Required Fields:
                    </div>
                    <div className="grid gap-2 sm:grid-cols-3">
                      {preview.missing_required_fields.map((reqField) => (
                        <div key={reqField}>
                          <label className="mb-1 block text-[11px] font-medium text-ink-700">
                            {reqField}
                          </label>
                          <select
                            value={manualMapping[reqField] ?? ""}
                            onChange={(e) => handleManualFieldChange(reqField, e.target.value)}
                            className="w-full rounded-lg border border-[#DCE6E0] bg-white px-2.5 py-1.5 text-xs text-ink-900"
                          >
                            <option value="">Select source column...</option>
                            {preview.source_headers.map((h) => (
                              <option key={h} value={h}>
                                {h}
                              </option>
                            ))}
                          </select>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {Object.keys(preview.ambiguous_fields).length > 0 && (
                  <div className="mb-3 space-y-2 rounded-xl border border-amber-200 bg-amber-50/80 p-3.5">
                    <div className="font-semibold text-amber-900">
                      Resolve Ambiguous Column Matches:
                    </div>
                    <div className="grid gap-2 sm:grid-cols-3">
                      {Object.entries(preview.ambiguous_fields).map(([canon, candidates]) => (
                        <div key={canon}>
                          <label className="mb-1 block text-[11px] font-medium text-ink-700">
                            {canon}
                          </label>
                          <select
                            value={manualMapping[canon] ?? ""}
                            onChange={(e) => handleManualFieldChange(canon, e.target.value)}
                            className="w-full rounded-lg border border-[#DCE6E0] bg-white px-2.5 py-1.5 text-xs text-ink-900"
                          >
                            <option value="">Select matching column...</option>
                            {candidates.map((c) => (
                              <option key={c} value={c}>
                                {c}
                              </option>
                            ))}
                          </select>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                <div className="grid gap-2 sm:grid-cols-3">
                  {Object.entries(preview.proposed_mapping).map(([canon, src]) => (
                    <div
                      key={canon}
                      className="rounded-lg border border-[#DCE6E0] bg-white px-2.5 py-2"
                    >
                      <span className="text-ink-500">{canon}</span> →{" "}
                      <span className="font-mono font-semibold text-ink-900">{src}</span>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </form>
        </div>

        {/* Processing Run History & Summary */}
        {runs.length > 0 && (
          <div className="rounded-2xl border border-[#DCE6E0] bg-white p-6 shadow-card">
            <h2 className="mb-3 text-sm font-bold text-ink-900">2. Processing Run History</h2>
            <div className="flex flex-wrap gap-2.5">
              {runs.map((r) => (
                <div
                  key={r.id}
                  onClick={() => setSelectedRunId(r.id)}
                  className={`cursor-pointer rounded-xl border px-3.5 py-2.5 text-left text-xs transition ${
                    r.id === selectedRunId
                      ? "border-forest-700 bg-forest-100 text-forest-900"
                      : "border-[#DCE6E0] bg-forest-50 text-ink-700 hover:border-forest-500/50"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2 font-bold">
                    <span>
                      {r.parser_type} • {r.status}
                    </span>
                    {r.status === "FAILED" && (
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          void handleRetryRun(r.id);
                        }}
                        className="inline-flex items-center gap-1 rounded-md bg-amber-100 px-2 py-0.5 text-[10px] font-semibold text-amber-800 hover:bg-amber-200"
                      >
                        <RotateCcw className="h-3 w-3" /> Retry
                      </button>
                    )}
                  </div>
                  <div className="mt-0.5 text-[11px] text-ink-500">
                    Rows: {r.total_rows} (Valid {r.valid_rows} / Warn {r.warning_rows} / Quar{" "}
                    {r.quarantined_rows} / Dup {r.duplicate_rows})
                  </div>
                  {r.error_message && (
                    <div className="mt-1 max-w-xs truncate text-[10px] text-rose-700">
                      {r.error_message}
                    </div>
                  )}
                </div>
              ))}
            </div>
          </div>
        )}

        {activeRun && activeRun.status === "COMPLETED" && (
          <>
            {/* Coverage Manifest */}
            {coverage && (
              <div className="rounded-2xl border border-[#DCE6E0] bg-white p-6 shadow-card">
                <h3 className="mb-3 flex items-center gap-2 text-sm font-bold text-ink-900">
                  <CheckCircle2 className="h-4 w-4 text-forest-700" />
                  3. Coverage Manifest ({coverage.coverage_classification})
                </h3>
                <div className="grid gap-3 text-xs sm:grid-cols-4">
                  <div className="rounded-xl border border-[#DCE6E0] bg-forest-50 p-3.5">
                    <div className="text-ink-500">Observed Start</div>
                    <div className="mt-1 font-semibold text-ink-900">
                      {coverage.observed_start
                        ? new Date(coverage.observed_start).toLocaleString()
                        : "—"}
                    </div>
                  </div>
                  <div className="rounded-xl border border-[#DCE6E0] bg-forest-50 p-3.5">
                    <div className="text-ink-500">Observed End</div>
                    <div className="mt-1 font-semibold text-ink-900">
                      {coverage.observed_end
                        ? new Date(coverage.observed_end).toLocaleString()
                        : "—"}
                    </div>
                  </div>
                  <div className="rounded-xl border border-[#DCE6E0] bg-amber-50 p-3.5">
                    <div className="text-amber-800">Detected Gaps (&gt;48h)</div>
                    <div className="mt-1 text-lg font-bold text-amber-900">
                      {coverage.detected_gaps.length}
                    </div>
                  </div>
                  <div className="rounded-xl border border-[#DCE6E0] bg-forest-50 p-3.5">
                    <div className="text-ink-500">Duplicates Flagged</div>
                    <div className="mt-1 text-lg font-bold text-forest-700">
                      {coverage.duplicate_rows}
                    </div>
                  </div>
                </div>
                {coverage.detected_gaps.length > 0 && (
                  <ul className="mt-3 space-y-1 text-xs text-amber-800">
                    {coverage.detected_gaps.map((g, i) => (
                      <li key={i}>
                        Gap: {new Date(g.gap_start).toLocaleString()} →{" "}
                        {new Date(g.gap_end).toLocaleString()} ({g.duration_hours}h) — {g.basis}
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            )}

            {/* Normalized Events Preview */}
            <div className="rounded-2xl border border-[#DCE6E0] bg-white p-6 shadow-card">
              <h3 className="mb-3 text-sm font-bold text-ink-900">
                4. Normalized Events Preview ({events.length})
              </h3>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-[#DCE6E0] text-ink-500">
                    <tr>
                      <th className="pb-2.5 font-semibold">Row</th>
                      <th className="pb-2.5 font-semibold">Status</th>
                      <th className="pb-2.5 font-semibold">Primary (Orig → Norm)</th>
                      <th className="pb-2.5 font-semibold">Timestamp (Orig → UTC)</th>
                      <th className="pb-2.5 font-semibold">Amount / IP</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#EAF0EC]">
                    {events.map((ev) => (
                      <tr key={ev.id} className="hover:bg-forest-50/50">
                        <td className="py-2.5 text-ink-500">#{ev.source_row_number}</td>
                        <td className="py-2.5">
                          <span
                            className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                              ev.validation_status === "VALID"
                                ? "bg-forest-100 text-forest-700"
                                : "bg-amber-100 text-amber-800"
                            }`}
                          >
                            {ev.validation_status}
                          </span>
                        </td>
                        <td className="py-2.5 text-ink-700">
                          {ev.primary_identifier_raw ?? "—"} →{" "}
                          <span className="font-mono font-semibold text-forest-700">
                            {ev.primary_identifier_norm ?? "—"}
                          </span>
                        </td>
                        <td className="py-2.5 text-ink-700">
                          {ev.original_timestamp_raw ?? "—"} →{" "}
                          {ev.normalized_timestamp_utc
                            ? new Date(ev.normalized_timestamp_utc).toISOString()
                            : "Uncertain"}
                        </td>
                        <td className="py-2.5 text-ink-900">
                          {ev.amount_decimal
                            ? `${ev.currency ?? ""} ${ev.amount_decimal}`
                            : ev.ip_address_norm ?? "—"}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            {/* Quarantine & Duplicates */}
            <div className="grid gap-6 lg:grid-cols-2">
              <div className="rounded-2xl border border-rose-200 bg-white p-6 shadow-card">
                <h3 className="mb-3 flex items-center gap-2 text-sm font-bold text-rose-800">
                  <AlertTriangle className="h-4 w-4 text-rose-600" />
                  5. Quarantined Rows ({quarantine.length})
                </h3>
                {quarantine.length === 0 ? (
                  <p className="text-xs text-ink-500">No rows quarantined.</p>
                ) : (
                  <ul className="space-y-2 text-xs">
                    {quarantine.map((q) => (
                      <li key={q.id} className="rounded-xl border border-rose-100 bg-rose-50/70 p-3">
                        <div className="font-semibold text-rose-800">
                          Row #{q.source_row_number} • {q.review_status}
                        </div>
                        <div className="mt-1 text-ink-700">{q.validation_errors.join("; ")}</div>
                      </li>
                    ))}
                  </ul>
                )}
              </div>

              <div className="rounded-2xl border border-[#DCE6E0] bg-white p-6 shadow-card">
                <h3 className="mb-3 text-sm font-bold text-ink-900">
                  6. Duplicate Candidates ({duplicates.length})
                </h3>
                {duplicates.length === 0 ? (
                  <p className="text-xs text-ink-500">No duplicates detected.</p>
                ) : (
                  <ul className="space-y-2 text-xs">
                    {duplicates.map((d) => (
                      <li
                        key={d.id}
                        className="rounded-xl border border-[#DCE6E0] bg-forest-50 p-3"
                      >
                        <div className="font-semibold text-forest-700">
                          {d.duplicate_kind} • {d.review_status}
                        </div>
                        <div className="mt-1 text-ink-700">{d.matching_basis}</div>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </div>
          </>
        )}
      </div>
    </PortalLayout>
  );
}
