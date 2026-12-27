import React, { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import {
  ArrowLeft,
  FileText,
  MessageSquare,
  Shield,
  Sparkles,
  Upload,
} from "lucide-react";
import {
  ApiError,
  apiRequest,
  apiUpload,
  CASE_STATUS_OPTIONS,
  CaseDetailData,
  CaseStatus,
  EVIDENCE_TYPES_BY_CATEGORY,
  EvidenceCategory,
  EvidenceListItem,
} from "../api/client";
import { useAuth } from "../auth/AuthContext";
import {
  CaseProgressTracker,
  EmptyState,
  ErrorAlert,
  InfoTooltip,
  PageHeader,
  SuccessAlert,
} from "../components/UiPrimitives";
import { PortalLayout } from "../layouts/PortalLayout";

export function PoliceCaseWorkspacePage() {
  const { id } = useParams<{ id: string }>();
  const { user } = useAuth();
  const [caseData, setCaseData] = useState<CaseDetailData | null>(null);
  const [evidenceList, setEvidenceList] = useState<EvidenceListItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);

  // Status update
  const [newStatus, setNewStatus] = useState<CaseStatus>("UNDER_INVESTIGATION");
  const [statusReason, setStatusReason] = useState("");

  // Investigation note
  const [noteCategory, setNoteCategory] = useState("");
  const [noteText, setNoteText] = useState("");

  // Evidence intake form
  const [evTitle, setEvTitle] = useState("");
  const [evCategory, setEvCategory] = useState<EvidenceCategory>("TELECOM");
  const [evType, setEvType] = useState<string>(EVIDENCE_TYPES_BY_CATEGORY.TELECOM[0]);
  const [evDesc, setEvDesc] = useState("");
  const [evSourceOrg, setEvSourceOrg] = useState("");
  const [evSourceRef, setEvSourceRef] = useState("");
  const [evDateReceived, setEvDateReceived] = useState(() => {
    const now = new Date();
    now.setMinutes(now.getMinutes() - now.getTimezoneOffset());
    return now.toISOString().slice(0, 16);
  });
  const [evReceivingOfficer, setEvReceivingOfficer] = useState(user?.full_name ?? "");
  const [evRemarks, setEvRemarks] = useState("");
  const [evFile, setEvFile] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);
  const [autoParsing, setAutoParsing] = useState(false);

  const handleEvidenceFilePick = (file: File | null) => {
    setEvFile(file);
    if (!file) return;
    const lower = file.name.toLowerCase();
    if (!evTitle) {
      setEvTitle(file.name.replace(/\.[^.]+$/, "").replace(/[_-]+/g, " "));
    }
    if (!evDesc) {
      setEvDesc(`Uploaded evidence file: ${file.name}`);
    }
    if (lower.includes("ipdr")) {
      setEvCategory("TELECOM");
      setEvType("IPDR");
      if (!evSourceOrg) setEvSourceOrg("Demo ISP");
    } else if (lower.includes("caf")) {
      setEvCategory("TELECOM");
      setEvType("CAF");
      if (!evSourceOrg) setEvSourceOrg("Demo Telecom");
    } else if (lower.includes("tower")) {
      setEvCategory("TELECOM");
      setEvType("Tower / Location Records");
      if (!evSourceOrg) setEvSourceOrg("Demo Telecom");
    } else if (lower.includes("cdr")) {
      setEvCategory("TELECOM");
      setEvType("CDR");
      if (!evSourceOrg) setEvSourceOrg("Demo Telecom");
    } else if (lower.includes("bank")) {
      setEvCategory("FINANCIAL");
      setEvType("Bank Statements");
      if (!evSourceOrg) setEvSourceOrg("Demo Bank");
    } else if (lower.includes("upi")) {
      setEvCategory("FINANCIAL");
      setEvType("UPI Transaction Records");
      if (!evSourceOrg) setEvSourceOrg("Demo UPI / NPCI");
    }
  };

  const loadWorkspace = useCallback(async () => {
    if (!id) return;
    try {
      const [c, ev] = await Promise.all([
        apiRequest<CaseDetailData>(`/police/cases/${id}`),
        apiRequest<EvidenceListItem[]>(`/police/cases/${id}/evidence`),
      ]);
      setCaseData(c);
      setNewStatus(c.status);
      setEvidenceList(ev);
      setError(null);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load case workspace.");
    } finally {
      setLoading(false);
    }
  }, [id]);

  useEffect(() => {
    void loadWorkspace();
  }, [loadWorkspace]);

  useEffect(() => {
    if (user?.full_name && !evReceivingOfficer) {
      setEvReceivingOfficer(user.full_name);
    }
  }, [user, evReceivingOfficer]);

  const handleAutoParseAll = async () => {
    if (!id) return;
    setAutoParsing(true);
    setError(null);
    setFeedback(null);
    try {
      const runs = await apiRequest<{ parser_type: string; status: string }[]>(
        `/police/cases/${id}/evidence/auto-process-all`,
        { method: "POST" }
      );
      if (runs.length === 0) {
        setFeedback(
          "All structured evidence files are already processed (or require manual mapping)."
        );
      } else {
        setFeedback(`Auto-parsed ${runs.length} evidence file(s) successfully.`);
      }
      await loadWorkspace();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Auto-parsing failed.");
    } finally {
      setAutoParsing(false);
    }
  };

  const handleStatusUpdate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!id) return;
    setError(null);
    setFeedback(null);
    try {
      await apiRequest(`/police/cases/${id}/status`, {
        method: "PATCH",
        body: JSON.stringify({ status: newStatus, reason: statusReason || null }),
      });
      setStatusReason("");
      setFeedback(`Case status updated to ${newStatus}.`);
      await loadWorkspace();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to update status.");
    }
  };

  const handleAddNote = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!id || !noteText.trim()) return;
    setError(null);
    setFeedback(null);
    try {
      await apiRequest(`/police/cases/${id}/notes`, {
        method: "POST",
        body: JSON.stringify({ category: noteCategory || null, note_text: noteText }),
      });
      setNoteCategory("");
      setNoteText("");
      setFeedback("Confidential investigation note added.");
      await loadWorkspace();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to add note.");
    }
  };

  const handleEvidenceUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!id || !evFile) return;
    setUploading(true);
    setError(null);
    setFeedback(null);
    try {
      const fd = new FormData();
      fd.append("title", evTitle);
      fd.append("category", evCategory);
      fd.append("evidence_type", evType);
      fd.append("description", evDesc);
      fd.append("source_organization", evSourceOrg);
      if (evSourceRef) fd.append("source_reference_number", evSourceRef);
      fd.append("date_received", new Date(evDateReceived).toISOString());
      fd.append("receiving_officer_name", evReceivingOfficer || user?.full_name || "Officer");
      if (evRemarks) fd.append("remarks", evRemarks);
      fd.append("file", evFile);

      const created = await apiUpload<EvidenceListItem>(`/police/cases/${id}/evidence`, fd);
      setEvTitle("");
      setEvDesc("");
      setEvSourceOrg("");
      setEvSourceRef("");
      setEvRemarks("");
      setEvFile(null);
      setFeedback(
        `Evidence ${created.evidence_number} uploaded and hashed (SHA-256: ${created.original_sha256.slice(0, 16)}...).`
      );
      await loadWorkspace();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Evidence upload failed.");
    } finally {
      setUploading(false);
    }
  };

  return (
    <PortalLayout
      portalTitle="Case Workspace"
      portalSubtitle="Case Management & Digital Evidence Intake"
    >
      <div className="space-y-6">
        <PageHeader
          title={caseData ? `${caseData.case_number} — ${caseData.title}` : "Case Workspace"}
          description="Upload digital evidence, process telecom and financial records, and track case progress."
          actions={
            <Link
              to="/police/cases"
              className="inline-flex items-center gap-1.5 rounded-xl border border-[#DCE6E0] bg-white px-3.5 py-2 text-xs font-semibold text-ink-900 hover:bg-forest-50"
            >
              <ArrowLeft className="h-3.5 w-3.5" />
              All Cases
            </Link>
          }
        />

        {id && (
          <CaseProgressTracker
            caseId={id}
            activeStep="overview"
            evidenceCount={evidenceList.length}
          />
        )}

        {loading && <div className="text-sm text-ink-500">Loading case workspace...</div>}
        {error && <ErrorAlert message={error} />}
        {feedback && <SuccessAlert message={feedback} />}

        {caseData && (
          <>
            {/* Case Overview & Status Controls */}
            <div className="rounded-2xl border border-[#DCE6E0] bg-white p-6 shadow-card">
              <div className="flex flex-wrap items-center justify-between gap-4">
                <div>
                  <div className="flex flex-wrap items-center gap-2.5">
                    <span className="rounded-full border border-emerald-200 bg-forest-100 px-3 py-0.5 text-xs font-semibold text-forest-700">
                      {caseData.status}
                    </span>
                    <span className="text-xs text-ink-500">
                      Origin Complaint:{" "}
                      <Link
                        to={`/police/complaints/${caseData.origin_complaint_id}`}
                        className="font-mono font-semibold text-forest-700 hover:underline"
                      >
                        {caseData.origin_complaint_ref}
                      </Link>
                    </span>
                    <span className="text-xs text-ink-500">• District: {caseData.district}</span>
                    <span className="text-xs text-ink-500">
                      • Evidence Items: {caseData.evidence_count}
                    </span>
                  </div>
                </div>

                <form onSubmit={handleStatusUpdate} className="flex flex-wrap items-center gap-2">
                  <select
                    value={newStatus}
                    onChange={(e) => setNewStatus(e.target.value as CaseStatus)}
                    className="rounded-xl border border-[#DCE6E0] bg-forest-50 px-3 py-2 text-xs text-ink-900 outline-none focus:border-forest-700"
                  >
                    {CASE_STATUS_OPTIONS.map((s) => (
                      <option key={s} value={s}>
                        {s}
                      </option>
                    ))}
                  </select>
                  <input
                    type="text"
                    value={statusReason}
                    onChange={(e) => setStatusReason(e.target.value)}
                    placeholder="Reason (required for ON_HOLD / CLOSED)"
                    className="rounded-xl border border-[#DCE6E0] bg-forest-50 px-3 py-2 text-xs text-ink-900 outline-none focus:border-forest-700"
                  />
                  <button
                    type="submit"
                    className="rounded-xl bg-forest-700 px-3.5 py-2 text-xs font-semibold text-white hover:bg-forest-900"
                  >
                    Update Status
                  </button>
                </form>
              </div>
              <p className="mt-4 rounded-xl border border-[#DCE6E0] bg-forest-50 p-3.5 text-xs leading-relaxed text-ink-700">
                {caseData.origin_complaint_summary}
              </p>
            </div>

            <div className="grid gap-6 lg:grid-cols-3">
              {/* Evidence Inventory + Intake (2 cols) */}
              <div className="space-y-6 lg:col-span-2">
                {/* Evidence Inventory */}
                <div className="rounded-2xl border border-[#DCE6E0] bg-white p-6 shadow-card">
                  <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
                    <h3 className="flex items-center gap-2 text-sm font-bold text-ink-900">
                      <Shield className="h-4 w-4 text-forest-700" />
                      Evidence Inventory ({evidenceList.length})
                      <InfoTooltip text="All uploaded evidence files are hashed with SHA-256 and stored read-only." />
                    </h3>
                    {evidenceList.length > 0 && (
                      <button
                        type="button"
                        disabled={autoParsing}
                        onClick={handleAutoParseAll}
                        className="inline-flex items-center gap-1.5 rounded-xl bg-forest-700 px-3.5 py-2 text-xs font-semibold text-white hover:bg-forest-900 disabled:opacity-50"
                      >
                        <Sparkles className="h-3.5 w-3.5" />
                        {autoParsing ? "Auto-Parsing..." : "Auto-Parse All Unprocessed"}
                      </button>
                    )}
                  </div>
                  {evidenceList.length === 0 ? (
                    <EmptyState
                      title="No digital evidence uploaded yet"
                      description="Use the Digital Evidence Intake form below to upload CDR, IPDR, CAF, bank statements, or supporting files."
                    />
                  ) : (
                    <div className="space-y-2.5">
                      {evidenceList.map((ev) => (
                        <div
                          key={ev.id}
                          className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[#DCE6E0] bg-forest-50/70 p-3.5 text-xs"
                        >
                          <div>
                            <div className="flex items-center gap-2">
                              <span className="font-mono font-bold text-forest-700">
                                {ev.evidence_number}
                              </span>
                              <span className="rounded-md bg-white px-2 py-0.5 text-[10px] font-medium text-ink-700 border border-[#DCE6E0]">
                                {ev.category} / {ev.evidence_type}
                              </span>
                            </div>
                            <div className="mt-1 font-semibold text-ink-900">{ev.title}</div>
                            <div className="mt-0.5 text-[11px] text-ink-500">
                              {ev.original_filename} • {ev.source_organization} • SHA-256:{" "}
                              <span className="font-mono">{ev.original_sha256.slice(0, 16)}...</span>
                            </div>
                          </div>
                          <div className="flex gap-2">
                            <Link
                              to={`/police/evidence/${ev.id}/process`}
                              className="inline-flex items-center gap-1 rounded-lg bg-forest-700 px-3 py-1.5 text-[11px] font-semibold text-white hover:bg-forest-900"
                            >
                              Parse &amp; Normalise
                            </Link>
                            <Link
                              to={`/police/evidence/${ev.id}`}
                              className="inline-flex items-center gap-1 rounded-lg border border-[#DCE6E0] bg-white px-3 py-1.5 text-[11px] font-semibold text-ink-900 hover:bg-forest-50"
                            >
                              <FileText className="h-3.5 w-3.5 text-forest-700" />
                              Inspect &amp; Custody
                            </Link>
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                {/* Evidence Intake Form */}
                <div className="rounded-2xl border border-[#DCE6E0] bg-white p-6 shadow-card">
                  <h3 className="mb-1 flex items-center gap-2 text-sm font-bold text-ink-900">
                    <Upload className="h-4 w-4 text-forest-700" />
                    Digital Evidence Intake
                  </h3>
                  <p className="mb-4 text-xs text-ink-500">
                    Pick a file first to auto-fill category and title. Originals are hashed with
                    SHA-256 and preserved read-only in the vault.
                  </p>

                  <form onSubmit={handleEvidenceUpload} className="grid gap-3 sm:grid-cols-2">
                    <div className="sm:col-span-2">
                      <label className="mb-1 block text-xs font-medium text-ink-700">
                        Evidence File (CSV, XLSX, PDF, PNG, JPG, TXT, JSON, EML)
                      </label>
                      <input
                        type="file"
                        required
                        accept=".csv,.tsv,.txt,.json,.eml,.pdf,.png,.jpg,.jpeg,.xlsx,.xls"
                        onChange={(e) => handleEvidenceFilePick(e.target.files?.[0] ?? null)}
                        className="w-full rounded-xl border border-dashed border-[#C7D8CE] bg-forest-50 px-3 py-2.5 text-xs text-ink-700"
                      />
                    </div>
                    <div className="sm:col-span-2">
                      <label className="mb-1 block text-xs font-medium text-ink-700">
                        Evidence Title
                      </label>
                      <input
                        type="text"
                        required
                        minLength={3}
                        value={evTitle}
                        onChange={(e) => setEvTitle(e.target.value)}
                        placeholder="e.g. Airtel CDR for Suspect MSISDN"
                        className="w-full rounded-xl border border-[#DCE6E0] bg-forest-50 px-3 py-2 text-xs text-ink-900 outline-none focus:border-forest-700"
                      />
                    </div>
                    <div>
                      <label className="mb-1 block text-xs font-medium text-ink-700">
                        Category
                      </label>
                      <select
                        value={evCategory}
                        onChange={(e) => {
                          const cat = e.target.value as EvidenceCategory;
                          setEvCategory(cat);
                          setEvType(EVIDENCE_TYPES_BY_CATEGORY[cat][0]);
                        }}
                        className="w-full rounded-xl border border-[#DCE6E0] bg-forest-50 px-3 py-2 text-xs text-ink-900 outline-none focus:border-forest-700"
                      >
                        <option value="TELECOM">TELECOM</option>
                        <option value="FINANCIAL">FINANCIAL</option>
                        <option value="DIGITAL">DIGITAL</option>
                      </select>
                    </div>
                    <div>
                      <label className="mb-1 block text-xs font-medium text-ink-700">
                        Evidence Type
                      </label>
                      <select
                        value={evType}
                        onChange={(e) => setEvType(e.target.value)}
                        className="w-full rounded-xl border border-[#DCE6E0] bg-forest-50 px-3 py-2 text-xs text-ink-900 outline-none focus:border-forest-700"
                      >
                        {EVIDENCE_TYPES_BY_CATEGORY[evCategory].map((t) => (
                          <option key={t} value={t}>
                            {t}
                          </option>
                        ))}
                      </select>
                    </div>
                    <div>
                      <label className="mb-1 block text-xs font-medium text-ink-700">
                        Source Organisation / Provider
                      </label>
                      <input
                        type="text"
                        required
                        value={evSourceOrg}
                        onChange={(e) => setEvSourceOrg(e.target.value)}
                        placeholder="e.g. Demo Telecom / Demo Bank"
                        className="w-full rounded-xl border border-[#DCE6E0] bg-forest-50 px-3 py-2 text-xs text-ink-900 outline-none focus:border-forest-700"
                      />
                    </div>
                    <div>
                      <label className="mb-1 block text-xs font-medium text-ink-700">
                        Source Reference No. (optional)
                      </label>
                      <input
                        type="text"
                        value={evSourceRef}
                        onChange={(e) => setEvSourceRef(e.target.value)}
                        className="w-full rounded-xl border border-[#DCE6E0] bg-forest-50 px-3 py-2 text-xs text-ink-900 outline-none focus:border-forest-700"
                      />
                    </div>
                    <div>
                      <label className="mb-1 block text-xs font-medium text-ink-700">
                        Date Received
                      </label>
                      <input
                        type="datetime-local"
                        required
                        value={evDateReceived}
                        onChange={(e) => setEvDateReceived(e.target.value)}
                        className="w-full rounded-xl border border-[#DCE6E0] bg-forest-50 px-3 py-2 text-xs text-ink-900 outline-none focus:border-forest-700"
                      />
                    </div>
                    <div>
                      <label className="mb-1 block text-xs font-medium text-ink-700">
                        Receiving Officer
                      </label>
                      <input
                        type="text"
                        required
                        value={evReceivingOfficer}
                        onChange={(e) => setEvReceivingOfficer(e.target.value)}
                        className="w-full rounded-xl border border-[#DCE6E0] bg-forest-50 px-3 py-2 text-xs text-ink-900 outline-none focus:border-forest-700"
                      />
                    </div>
                    <div className="sm:col-span-2">
                      <label className="mb-1 block text-xs font-medium text-ink-700">
                        Description
                      </label>
                      <textarea
                        required
                        minLength={5}
                        rows={2}
                        value={evDesc}
                        onChange={(e) => setEvDesc(e.target.value)}
                        className="w-full rounded-xl border border-[#DCE6E0] bg-forest-50 px-3 py-2 text-xs text-ink-900 outline-none focus:border-forest-700"
                      />
                    </div>
                    <div className="sm:col-span-2">
                      <button
                        type="submit"
                        disabled={uploading}
                        className="w-full rounded-xl bg-forest-700 py-2.5 text-xs font-semibold text-white hover:bg-forest-900 disabled:opacity-50"
                      >
                        {uploading ? "Hashing & Storing Original..." : "Upload & Register Evidence"}
                      </button>
                    </div>
                  </form>
                </div>
              </div>

              {/* Right Column: Assignments, Notes, Timeline */}
              <div className="space-y-6">
                <div className="rounded-2xl border border-[#DCE6E0] bg-white p-6 shadow-card">
                  <h3 className="mb-3 text-sm font-bold text-ink-900">Assigned Officers</h3>
                  <ul className="space-y-2 text-xs">
                    {caseData.assignments.map((a) => (
                      <li
                        key={a.id}
                        className="rounded-xl border border-[#DCE6E0] bg-forest-50 p-3 text-ink-700"
                      >
                        <div className="flex items-center justify-between">
                          <span className="font-semibold text-ink-900">{a.io_full_name}</span>
                          <span
                            className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                              a.is_active
                                ? "bg-forest-100 text-forest-700"
                                : "bg-slate-200 text-ink-500"
                            }`}
                          >
                            {a.is_active ? "ACTIVE" : "UNASSIGNED"}
                          </span>
                        </div>
                        <div className="text-[11px] text-ink-500">{a.io_email}</div>
                      </li>
                    ))}
                  </ul>
                </div>

                <div className="rounded-2xl border border-[#DCE6E0] bg-white p-6 shadow-card">
                  <h3 className="mb-3 flex items-center gap-2 text-sm font-bold text-ink-900">
                    <MessageSquare className="h-4 w-4 text-forest-700" />
                    Confidential Investigation Notes
                  </h3>
                  <div className="mb-3 max-h-48 space-y-2 overflow-y-auto">
                    {caseData.investigation_notes.length === 0 ? (
                      <p className="text-xs text-ink-500">No investigation notes yet.</p>
                    ) : (
                      caseData.investigation_notes.map((n) => (
                        <div
                          key={n.id}
                          className="rounded-xl border border-[#DCE6E0] bg-forest-50 p-3 text-xs"
                        >
                          <div className="text-[10px] font-semibold text-forest-700">
                            {n.author_name} {n.category ? `• ${n.category}` : ""}
                          </div>
                          <p className="mt-1 text-ink-900">{n.note_text}</p>
                        </div>
                      ))
                    )}
                  </div>
                  <form onSubmit={handleAddNote} className="space-y-2">
                    <input
                      type="text"
                      value={noteCategory}
                      onChange={(e) => setNoteCategory(e.target.value)}
                      placeholder="Category (optional)"
                      className="w-full rounded-xl border border-[#DCE6E0] bg-forest-50 px-3 py-2 text-xs text-ink-900 outline-none focus:border-forest-700"
                    />
                    <textarea
                      required
                      rows={2}
                      value={noteText}
                      onChange={(e) => setNoteText(e.target.value)}
                      placeholder="Add confidential case note..."
                      className="w-full rounded-xl border border-[#DCE6E0] bg-forest-50 px-3 py-2 text-xs text-ink-900 outline-none focus:border-forest-700"
                    />
                    <button
                      type="submit"
                      className="w-full rounded-xl border border-[#DCE6E0] bg-white py-2 text-xs font-semibold text-ink-900 hover:bg-forest-50"
                    >
                      Save Investigation Note
                    </button>
                  </form>
                </div>

                <div className="rounded-2xl border border-[#DCE6E0] bg-white p-6 shadow-card">
                  <h3 className="mb-3 text-sm font-bold text-ink-900">Case Activity Timeline</h3>
                  <ul className="space-y-2 text-xs">
                    {caseData.status_history.length === 0 ? (
                      <li className="text-ink-500">Case opened.</li>
                    ) : (
                      caseData.status_history.map((h) => (
                        <li
                          key={h.id}
                          className="rounded-xl border border-[#DCE6E0] bg-forest-50 p-2.5"
                        >
                          <span className="font-semibold text-forest-700">{h.to_status}</span>
                          {h.reason && <span className="text-ink-700"> — {h.reason}</span>}
                          <div className="mt-0.5 text-[10px] text-ink-500">
                            {new Date(h.created_at).toLocaleString()}
                          </div>
                        </li>
                      ))
                    )}
                  </ul>
                </div>
              </div>
            </div>
          </>
        )}
      </div>
    </PortalLayout>
  );
}
