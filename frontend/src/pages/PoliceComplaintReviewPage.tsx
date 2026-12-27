import React, { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import {
  ArrowLeft,
  Check,
  FolderOpen,
  FolderPlus,
  HelpCircle,
  ShieldAlert,
  XCircle,
} from "lucide-react";
import { ApiError, apiRequest, PoliceComplaintDetail } from "../api/client";
import { StatusBadge } from "../components/StatusBadge";
import { ErrorAlert, PageHeader, SuccessAlert } from "../components/UiPrimitives";
import { PortalLayout } from "../layouts/PortalLayout";

export function PoliceComplaintReviewPage() {
  const { id } = useParams<{ id: string }>();
  const [complaint, setComplaint] = useState<PoliceComplaintDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [actionMsg, setActionMsg] = useState<string | null>(null);

  const [infoQuestion, setInfoQuestion] = useState("");
  const [internalNote, setInternalNote] = useState("");
  const [rejectReason, setRejectReason] = useState("");
  const [rejectPublicMsg, setRejectPublicMsg] = useState("");
  const [confirmCreateCase, setConfirmCreateCase] = useState(false);

  const loadDetail = useCallback(async () => {
    if (!id) return;
    try {
      const data = await apiRequest<PoliceComplaintDetail>(`/police/complaints/${id}`);
      setComplaint(data);
      setError(null);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load complaint.");
    } finally {
      setLoading(false);
    }
  }, [id]);

  useEffect(() => {
    void loadDetail();
  }, [loadDetail]);

  const runAction = async (fn: () => Promise<unknown>, successText: string) => {
    setError(null);
    setActionMsg(null);
    try {
      await fn();
      setActionMsg(successText);
      await loadDetail();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Action failed.");
    }
  };

  const handleRequestInfo = (e: React.FormEvent) => {
    e.preventDefault();
    if (!id || !infoQuestion.trim()) return;
    void runAction(async () => {
      await apiRequest(`/police/complaints/${id}/request-information`, {
        method: "POST",
        body: JSON.stringify({ question_text: infoQuestion }),
      });
      setInfoQuestion("");
    }, "Information request sent to complainant.");
  };

  const handleAddInternalNote = (e: React.FormEvent) => {
    e.preventDefault();
    if (!id || !internalNote.trim()) return;
    void runAction(async () => {
      await apiRequest(`/police/complaints/${id}/internal-notes`, {
        method: "POST",
        body: JSON.stringify({ note_text: internalNote }),
      });
      setInternalNote("");
    }, "Confidential internal note saved.");
  };

  const handleReject = (e: React.FormEvent) => {
    e.preventDefault();
    if (!id || !rejectReason.trim() || !rejectPublicMsg.trim()) return;
    void runAction(async () => {
      await apiRequest(`/police/complaints/${id}/reject`, {
        method: "POST",
        body: JSON.stringify({ reason: rejectReason, public_explanation: rejectPublicMsg }),
      });
      setRejectReason("");
      setRejectPublicMsg("");
    }, "Complaint rejected and closed.");
  };

  const handleCreateCase = () => {
    if (!id) return;
    setConfirmCreateCase(false);
    void runAction(async () => {
      await apiRequest(`/police/complaints/${id}/create-case`, { method: "POST" });
    }, "Investigation case created and assigned.");
  };

  return (
    <PortalLayout
      portalTitle="Investigation Workbench"
      portalSubtitle="Complaint Verification & Case Creation"
    >
      <div className="space-y-6">
        <PageHeader
          title="Complaint Review"
          description="Verify complainant details, request clarifications if needed, or create an investigation case."
          actions={
            <Link
              to="/police/queue"
              className="inline-flex items-center gap-1.5 rounded-xl border border-[#DCE6E0] bg-white px-3.5 py-2 text-xs font-semibold text-ink-900 hover:bg-forest-50"
            >
              <ArrowLeft className="h-3.5 w-3.5" />
              Back to Queue
            </Link>
          }
        />

        {loading && <div className="text-sm text-ink-500">Loading complaint...</div>}
        {error && <ErrorAlert message={error} />}
        {actionMsg && <SuccessAlert message={actionMsg} />}

        {complaint && (
          <>
            <div className="flex flex-col justify-between gap-4 rounded-2xl border border-[#DCE6E0] bg-white p-6 shadow-card sm:flex-row sm:items-center">
              <div>
                <div className="flex flex-wrap items-center gap-3">
                  <span className="font-mono text-base font-bold text-forest-700">
                    {complaint.reference_number}
                  </span>
                  <StatusBadge status={complaint.status} />
                </div>
                <h2 className="mt-1.5 text-lg font-bold text-ink-900">{complaint.category}</h2>
                {complaint.linked_case && (
                  <div className="mt-2 flex items-center gap-2 text-xs font-semibold text-forest-700">
                    <span>
                      Linked Investigation Case: {complaint.linked_case.case_number} (
                      {complaint.linked_case.status})
                    </span>
                    <Link
                      to={`/police/cases/${complaint.linked_case.id}`}
                      className="inline-flex items-center gap-1 rounded-lg bg-forest-100 px-2.5 py-1 text-[11px] font-semibold text-forest-900 hover:bg-forest-500/20"
                    >
                      <FolderOpen className="h-3 w-3" />
                      Open Case
                    </Link>
                  </div>
                )}
              </div>

              {!complaint.linked_case && complaint.status !== "REJECTED_CLOSED" && (
                <button
                  type="button"
                  onClick={() => setConfirmCreateCase(true)}
                  className="inline-flex items-center gap-2 rounded-xl bg-forest-700 px-4 py-2.5 text-xs font-semibold text-white transition hover:bg-forest-900"
                >
                  <FolderPlus className="h-4 w-4" />
                  CREATE INVESTIGATION CASE
                </button>
              )}
            </div>

            {confirmCreateCase && (
              <div className="rounded-2xl border border-forest-500/40 bg-forest-100 p-5">
                <h3 className="text-sm font-bold text-forest-900">
                  Confirm Investigation Case Creation
                </h3>
                <p className="mt-1 text-xs text-ink-700">
                  This will create a new investigation case linked to{" "}
                  <strong>{complaint.reference_number}</strong>, assign it to you, and update the
                  complaint status to <strong>ACCEPTED_FOR_INVESTIGATION</strong>.
                </p>
                <div className="mt-4 flex gap-3">
                  <button
                    type="button"
                    onClick={handleCreateCase}
                    className="rounded-xl bg-forest-700 px-4 py-2 text-xs font-semibold text-white hover:bg-forest-900"
                  >
                    Confirm &amp; Create Case
                  </button>
                  <button
                    type="button"
                    onClick={() => setConfirmCreateCase(false)}
                    className="rounded-xl border border-[#DCE6E0] bg-white px-4 py-2 text-xs font-medium text-ink-700 hover:bg-forest-50"
                  >
                    Cancel
                  </button>
                </div>
              </div>
            )}

            <div className="grid gap-6 lg:grid-cols-3">
              {/* Left 2 cols */}
              <div className="space-y-6 lg:col-span-2">
                <div className="grid gap-4 rounded-2xl border border-[#DCE6E0] bg-white p-6 shadow-card sm:grid-cols-2">
                  <div>
                    <h3 className="mb-2 text-sm font-bold text-ink-900">
                      1. Complainant Information
                    </h3>
                    <div className="space-y-1.5 text-xs text-ink-700">
                      <p>
                        <span className="text-ink-500">Name:</span> {complaint.complainant_name}
                      </p>
                      <p>
                        <span className="text-ink-500">Phone:</span> {complaint.complainant_phone}
                      </p>
                      <p>
                        <span className="text-ink-500">Email:</span> {complaint.complainant_email}
                      </p>
                      <p>
                        <span className="text-ink-500">Location:</span> {complaint.address},{" "}
                        {complaint.district}, {complaint.state}
                      </p>
                    </div>
                  </div>
                  <div>
                    <h3 className="mb-2 text-sm font-bold text-ink-900">2. Transaction Details</h3>
                    <div className="space-y-1.5 text-xs text-ink-700">
                      <p>
                        <span className="text-ink-500">Amount Lost:</span>{" "}
                        {complaint.amount_lost ? `₹${complaint.amount_lost}` : "—"}
                      </p>
                      <p>
                        <span className="text-ink-500">UTR / Txn ID:</span>{" "}
                        {complaint.transaction_id ?? "—"}
                      </p>
                      <p>
                        <span className="text-ink-500">Bank:</span> {complaint.bank_name ?? "—"}
                      </p>
                      <p>
                        <span className="text-ink-500">Account / UPI:</span>{" "}
                        {complaint.account_or_upi ?? "—"}
                      </p>
                    </div>
                  </div>
                </div>

                <div className="rounded-2xl border border-[#DCE6E0] bg-white p-6 shadow-card">
                  <h3 className="mb-2 text-sm font-bold text-ink-900">
                    3. Incident Description &amp; Reported Identifiers
                  </h3>
                  <p className="whitespace-pre-wrap text-xs leading-relaxed text-ink-700">
                    {complaint.incident_description}
                  </p>
                  {complaint.suspected_identifiers && (
                    <div className="mt-4 rounded-xl border border-[#DCE6E0] bg-forest-50 p-3.5 text-xs">
                      <span className="font-semibold text-forest-900">Reported Identifiers: </span>
                      <span className="text-ink-700">{complaint.suspected_identifiers}</span>
                    </div>
                  )}
                </div>

                <div className="rounded-2xl border border-[#DCE6E0] bg-white p-6 shadow-card">
                  <h3 className="mb-3 text-sm font-bold text-ink-900">
                    4. Uploaded Attachments ({complaint.attachments.length})
                  </h3>
                  {complaint.attachments.length === 0 ? (
                    <p className="text-xs text-ink-500">No attachments uploaded.</p>
                  ) : (
                    <ul className="space-y-2 text-xs">
                      {complaint.attachments.map((att) => (
                        <li
                          key={att.id}
                          className="flex items-center justify-between rounded-xl border border-[#DCE6E0] bg-forest-50 p-3"
                        >
                          <div>
                            <div className="font-semibold text-ink-900">
                              {att.original_filename}
                            </div>
                            <div className="text-[11px] text-ink-500">
                              {att.detected_mime_type} • {Math.ceil(att.file_size_bytes / 1024)} KB
                            </div>
                          </div>
                          <span className="font-mono text-[10px] text-ink-500">
                            {att.sha256_hash.slice(0, 16)}...
                          </span>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>

                <div className="rounded-2xl border border-[#DCE6E0] bg-white p-6 shadow-card">
                  <h3 className="mb-3 text-sm font-bold text-ink-900">
                    5. Public Status History &amp; Complainant Responses
                  </h3>
                  <ul className="space-y-2 text-xs">
                    {complaint.status_history.map((h) => (
                      <li
                        key={h.id}
                        className="rounded-xl border border-[#DCE6E0] bg-forest-50 p-3"
                      >
                        <span className="font-semibold text-forest-700">{h.to_status}</span>
                        {h.public_note && <span className="text-ink-700"> — {h.public_note}</span>}
                        <div className="mt-0.5 text-[10px] text-ink-500">
                          {new Date(h.created_at).toLocaleString()}
                        </div>
                      </li>
                    ))}
                  </ul>
                  {complaint.responses.length > 0 && (
                    <div className="mt-4 space-y-2">
                      <div className="text-xs font-semibold text-amber-800">
                        Complainant Information Responses:
                      </div>
                      {complaint.responses.map((r) => (
                        <div
                          key={r.id}
                          className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900"
                        >
                          {r.response_text}
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>

              {/* Right col */}
              <div className="space-y-6">
                <div className="rounded-2xl border border-rose-200 bg-white p-6 shadow-card">
                  <h3 className="mb-1 flex items-center gap-2 text-sm font-bold text-rose-800">
                    <ShieldAlert className="h-4 w-4 text-rose-600" />
                    Confidential Internal Notes
                  </h3>
                  <p className="mb-3 text-[11px] text-ink-500">
                    Private to Police. Never exposed to the Complainant Portal.
                  </p>
                  <div className="mb-3 max-h-48 space-y-2 overflow-y-auto">
                    {complaint.internal_notes.length === 0 ? (
                      <p className="text-xs text-ink-500">No internal notes yet.</p>
                    ) : (
                      complaint.internal_notes.map((n) => (
                        <div
                          key={n.id}
                          className="rounded-xl border border-rose-100 bg-rose-50/60 p-3 text-xs text-ink-900"
                        >
                          <p>{n.note_text}</p>
                          <div className="mt-1 text-[10px] text-ink-500">
                            {new Date(n.created_at).toLocaleString()}
                          </div>
                        </div>
                      ))
                    )}
                  </div>
                  <form onSubmit={handleAddInternalNote} className="space-y-2">
                    <textarea
                      required
                      rows={2}
                      value={internalNote}
                      onChange={(e) => setInternalNote(e.target.value)}
                      placeholder="Add confidential internal note..."
                      className="w-full rounded-xl border border-[#DCE6E0] bg-forest-50 px-3 py-2 text-xs text-ink-900 outline-none focus:border-rose-400"
                    />
                    <button
                      type="submit"
                      className="w-full rounded-xl border border-rose-200 bg-rose-50 py-2 text-xs font-semibold text-rose-800 hover:bg-rose-100"
                    >
                      Save Internal Note
                    </button>
                  </form>
                </div>

                {complaint.status !== "REJECTED_CLOSED" && (
                  <div className="space-y-4 rounded-2xl border border-[#DCE6E0] bg-white p-6 shadow-card">
                    <h3 className="text-sm font-bold text-ink-900">Officer Review Actions</h3>

                    <form onSubmit={handleRequestInfo} className="space-y-2">
                      <label className="flex items-center gap-1.5 text-xs font-semibold text-amber-800">
                        <HelpCircle className="h-3.5 w-3.5 text-amber-600" />
                        Request Additional Information
                      </label>
                      <textarea
                        required
                        minLength={5}
                        rows={2}
                        value={infoQuestion}
                        onChange={(e) => setInfoQuestion(e.target.value)}
                        placeholder="Question for complainant..."
                        className="w-full rounded-xl border border-[#DCE6E0] bg-forest-50 px-3 py-2 text-xs text-ink-900 outline-none focus:border-amber-500"
                      />
                      <button
                        type="submit"
                        className="w-full rounded-xl border border-amber-200 bg-amber-50 py-2 text-xs font-semibold text-amber-900 hover:bg-amber-100"
                      >
                        Send Information Request
                      </button>
                    </form>

                    {(complaint.status === "INFORMATION_REQUESTED" ||
                      complaint.status === "INFORMATION_RECEIVED") && (
                      <button
                        type="button"
                        onClick={() =>
                          runAction(
                            () =>
                              apiRequest(`/police/complaints/${id}/mark-information-received`, {
                                method: "POST",
                                body: JSON.stringify({}),
                              }),
                            "Information marked received; returned to review."
                          )
                        }
                        className="w-full rounded-xl border border-forest-500/40 bg-forest-100 py-2 text-xs font-semibold text-forest-900 hover:bg-forest-500/20"
                      >
                        Mark Information Received
                      </button>
                    )}

                    <button
                      type="button"
                      onClick={() =>
                        runAction(
                          () =>
                            apiRequest(`/police/complaints/${id}/accept`, {
                              method: "POST",
                              body: JSON.stringify({}),
                            }),
                          "Complaint marked accepted (ready for explicit case creation)."
                        )
                      }
                      className="flex w-full items-center justify-center gap-1.5 rounded-xl bg-forest-700 py-2.5 text-xs font-semibold text-white hover:bg-forest-900"
                    >
                      <Check className="h-3.5 w-3.5" />
                      Accept for Investigation
                    </button>

                    {!complaint.linked_case && (
                      <form
                        onSubmit={handleReject}
                        className="space-y-2 border-t border-[#EAF0EC] pt-4"
                      >
                        <label className="flex items-center gap-1.5 text-xs font-semibold text-rose-800">
                          <XCircle className="h-3.5 w-3.5 text-rose-600" />
                          Reject / Close Complaint
                        </label>
                        <input
                          type="text"
                          required
                          minLength={5}
                          value={rejectReason}
                          onChange={(e) => setRejectReason(e.target.value)}
                          placeholder="Internal decision reason"
                          className="w-full rounded-xl border border-[#DCE6E0] bg-forest-50 px-3 py-2 text-xs text-ink-900 outline-none focus:border-rose-400"
                        />
                        <input
                          type="text"
                          required
                          minLength={5}
                          value={rejectPublicMsg}
                          onChange={(e) => setRejectPublicMsg(e.target.value)}
                          placeholder="Public-facing explanation"
                          className="w-full rounded-xl border border-[#DCE6E0] bg-forest-50 px-3 py-2 text-xs text-ink-900 outline-none focus:border-rose-400"
                        />
                        <button
                          type="submit"
                          className="w-full rounded-xl bg-rose-700 py-2 text-xs font-semibold text-white hover:bg-rose-800"
                        >
                          Reject &amp; Close Complaint
                        </button>
                      </form>
                    )}
                  </div>
                )}
              </div>
            </div>
          </>
        )}
      </div>
    </PortalLayout>
  );
}
