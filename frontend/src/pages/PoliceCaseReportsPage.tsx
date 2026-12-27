import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ArrowLeft, Download, FileText, PlusCircle, ShieldCheck } from "lucide-react";
import {
  ApiError,
  apiRequest,
  ReportDetailData,
  ReportSummaryData,
  ReportType,
} from "../api/client";
import {
  CaseProgressTracker,
  EmptyState,
  ErrorAlert,
  PageHeader,
  SuccessAlert,
} from "../components/UiPrimitives";
import { PortalLayout } from "../layouts/PortalLayout";

const REPORT_TYPES: { type: ReportType; title: string; desc: string }[] = [
  {
    type: "INVESTIGATION_SUMMARY",
    title: "Investigation Summary Report",
    desc: "Cover page, case overview, timeline, identified entities, findings, evidence gaps, and current status.",
  },
  {
    type: "DIGITAL_EVIDENCE_ANALYSIS",
    title: "Digital Evidence Analysis Report",
    desc: "Evidence register, SHA-256 hashes, parsing summary, normalised events, correlations, chain of custody, and coverage gaps.",
  },
  {
    type: "APCI_INTELLIGENCE",
    title: "APCI Intelligence Report",
    desc: "APCI methodology, proof-carrying claims, Semantic Ceilings, Assumption Ledger, Interpretation Sweep, counter-evidence, and AUV rankings.",
  },
];

export function PoliceCaseReportsPage() {
  const { id } = useParams<{ id: string }>();
  const [selectedType, setSelectedType] = useState<ReportType>("INVESTIGATION_SUMMARY");
  const [reports, setReports] = useState<ReportSummaryData[]>([]);
  const [preview, setPreview] = useState<ReportDetailData | null>(null);
  const [generating, setGenerating] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);

  const loadReports = useCallback(async () => {
    if (!id) return;
    try {
      const list = await apiRequest<ReportSummaryData[]>(`/police/cases/${id}/reports`);
      setReports(list);
      if (list.length > 0 && !preview) {
        const det = await apiRequest<ReportDetailData>(`/police/reports/${list[0].id}`);
        setPreview(det);
      }
      setError(null);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load reports.");
    }
  }, [id, preview]);

  useEffect(() => {
    void loadReports();
  }, [loadReports]);

  const handleGenerate = async () => {
    if (!id) return;
    setGenerating(true);
    setError(null);
    setFeedback(null);
    try {
      const created = await apiRequest<ReportDetailData>(`/police/cases/${id}/reports`, {
        method: "POST",
        body: JSON.stringify({ report_type: selectedType }),
      });
      setPreview(created);
      setFeedback(`Generated ${created.report_reference} (v${created.version_number}).`);
      await loadReports();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Report generation failed.");
    } finally {
      setGenerating(false);
    }
  };

  const handleSelectReport = async (reportId: string) => {
    const det = await apiRequest<ReportDetailData>(`/police/reports/${reportId}`);
    setPreview(det);
  };

  const handleVerifyIntegrity = async (reportId: string) => {
    const res = await apiRequest<{ status: string; computed_sha256: string | null }>(
      `/police/reports/${reportId}/verify`,
      { method: "POST" }
    );
    setFeedback(`Report PDF integrity check: ${res.status}`);
  };

  const activeDesc = REPORT_TYPES.find((r) => r.type === selectedType)?.desc ?? "";

  return (
    <PortalLayout
      portalTitle="Investigation Reports"
      portalSubtitle="Immutable, Hash-Verified & Versioned PDF Generation"
    >
      <div className="space-y-6">
        <PageHeader
          title="Investigation Reports"
          description="Generate immutable, SHA-256 verified PDF reports from live case evidence, intelligence findings, and APCI claims."
          actions={
            <Link
              to={`/police/cases/${id}`}
              className="inline-flex items-center gap-1.5 rounded-xl border border-[#DCE6E0] bg-white px-3.5 py-2 text-xs font-semibold text-ink-900 hover:bg-forest-50"
            >
              <ArrowLeft className="h-3.5 w-3.5" />
              Back to Case
            </Link>
          }
        />

        {id && (
          <CaseProgressTracker caseId={id} activeStep="reports" reportsCount={reports.length} />
        )}

        {error && <ErrorAlert message={error} />}
        {feedback && <SuccessAlert message={feedback} />}

        {/* Report Generation Panel */}
        <div className="rounded-2xl border border-[#DCE6E0] bg-white p-6 shadow-card">
          <h2 className="mb-3 flex items-center gap-2 text-sm font-bold text-ink-900">
            <PlusCircle className="h-4 w-4 text-forest-700" />
            Generate New Report Version
          </h2>
          <div className="grid gap-4 sm:grid-cols-3">
            {REPORT_TYPES.map((rt) => (
              <button
                key={rt.type}
                type="button"
                onClick={() => setSelectedType(rt.type)}
                className={`rounded-2xl border p-4 text-left text-xs transition ${
                  selectedType === rt.type
                    ? "border-forest-700 bg-forest-100/80 text-forest-900 shadow-sm"
                    : "border-[#DCE6E0] bg-forest-50/60 text-ink-700 hover:border-forest-500/50"
                }`}
              >
                <div className="font-bold text-forest-900">{rt.title}</div>
                <p className="mt-1.5 text-[11px] leading-relaxed text-ink-500">{rt.desc}</p>
              </button>
            ))}
          </div>
          <div className="mt-4 flex flex-wrap items-center justify-between gap-3 border-t border-[#EAF0EC] pt-4">
            <span className="text-xs text-ink-500">{activeDesc}</span>
            <button
              type="button"
              disabled={generating}
              onClick={handleGenerate}
              className="inline-flex items-center gap-2 rounded-xl bg-forest-700 px-4 py-2.5 text-xs font-semibold text-white hover:bg-forest-900 disabled:opacity-50"
            >
              <FileText className="h-3.5 w-3.5" />
              {generating ? "Generating PDF..." : "Generate Report PDF"}
            </button>
          </div>
        </div>

        <div className="grid gap-6 lg:grid-cols-3">
          {/* Report History */}
          <div className="rounded-2xl border border-[#DCE6E0] bg-white p-5 shadow-card">
            <h3 className="mb-3 text-sm font-bold text-ink-900">
              Report Version History ({reports.length})
            </h3>
            {reports.length === 0 ? (
              <p className="text-xs text-ink-500">No reports generated for this case yet.</p>
            ) : (
              <div className="space-y-2">
                {reports.map((r) => (
                  <button
                    key={r.id}
                    type="button"
                    onClick={() => void handleSelectReport(r.id)}
                    className={`w-full rounded-xl border p-3 text-left text-xs transition ${
                      preview?.id === r.id
                        ? "border-forest-700 bg-forest-100/80"
                        : "border-[#DCE6E0] bg-forest-50/60 hover:border-forest-500/50"
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <span className="font-mono font-bold text-forest-700">
                        {r.report_reference}
                      </span>
                      <span className="rounded-full bg-white px-2 py-0.5 text-[10px] font-semibold text-ink-700 border border-[#DCE6E0]">
                        v{r.version_number}
                      </span>
                    </div>
                    <div className="mt-1 text-[11px] text-ink-700">
                      {r.report_type} • {r.generated_by_name}
                    </div>
                    <div className="mt-0.5 font-mono text-[10px] text-ink-500">
                      SHA-256: {r.file_sha256.slice(0, 18)}...
                    </div>
                  </button>
                ))}
              </div>
            )}
          </div>

          {/* Report Preview & Details */}
          <div className="rounded-2xl border border-[#DCE6E0] bg-white p-6 shadow-card lg:col-span-2">
            {!preview ? (
              <EmptyState
                title="No report selected"
                description="Select a report from the version history or generate a new PDF above."
              />
            ) : (
              <div className="space-y-4 text-xs">
                <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#EAF0EC] pb-4">
                  <div>
                    <div className="font-mono text-sm font-bold text-forest-700">
                      {preview.report_reference} (v{preview.version_number})
                    </div>
                    <div className="mt-0.5 text-ink-500">
                      {preview.report_type} • {Math.ceil(preview.file_size_bytes / 1024)} KB •{" "}
                      {new Date(preview.generated_at).toLocaleString()}
                    </div>
                  </div>
                  <div className="flex gap-2">
                    <button
                      type="button"
                      onClick={() => void handleVerifyIntegrity(preview.id)}
                      className="inline-flex items-center gap-1.5 rounded-xl border border-[#DCE6E0] bg-white px-3 py-2 font-semibold text-forest-700 hover:bg-forest-50"
                    >
                      <ShieldCheck className="h-3.5 w-3.5" />
                      Verify PDF Hash
                    </button>
                    <a
                      href={`/api/v1/police/reports/${preview.id}/download`}
                      className="inline-flex items-center gap-1.5 rounded-xl bg-forest-700 px-3.5 py-2 font-semibold text-white hover:bg-forest-900"
                    >
                      <Download className="h-3.5 w-3.5" />
                      Download PDF
                    </a>
                  </div>
                </div>

                <div className="rounded-xl border border-[#DCE6E0] bg-forest-50 p-3.5">
                  <div className="text-ink-500">Immutable PDF SHA-256</div>
                  <div className="mt-1 break-all font-mono font-semibold text-forest-900">
                    {preview.file_sha256}
                  </div>
                </div>

                {preview.report_metadata.warnings && preview.report_metadata.warnings.length > 0 && (
                  <div className="rounded-xl border border-amber-200 bg-amber-50 p-3.5 text-amber-900">
                    <strong>Validation Warnings:</strong>{" "}
                    {preview.report_metadata.warnings.join(" ")}
                  </div>
                )}

                <div className="grid gap-3 sm:grid-cols-2">
                  <div className="rounded-xl border border-[#DCE6E0] bg-forest-50 p-4">
                    <div className="text-ink-500">Evidence Records in Snapshot</div>
                    <div className="mt-1 text-xl font-bold text-ink-900">
                      {preview.report_metadata.evidence_count ?? 0}
                    </div>
                  </div>
                  <div className="rounded-xl border border-[#DCE6E0] bg-forest-50 p-4">
                    <div className="text-ink-500">APCI Claims in Snapshot</div>
                    <div className="mt-1 text-xl font-bold text-ink-900">
                      {preview.report_metadata.claims_count ?? 0}
                    </div>
                  </div>
                </div>
              </div>
            )}
          </div>
        </div>
      </div>
    </PortalLayout>
  );
}
