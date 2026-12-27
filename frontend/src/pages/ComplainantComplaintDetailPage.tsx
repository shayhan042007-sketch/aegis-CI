import React, { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ArrowLeft, Paperclip, Send, Clock } from "lucide-react";
import { ApiError, apiRequest, apiUpload, ComplaintDetail } from "../api/client";
import { StatusBadge } from "../components/StatusBadge";
import { ErrorAlert } from "../components/UiPrimitives";
import { PortalLayout } from "../layouts/PortalLayout";

export function ComplainantComplaintDetailPage() {
  const { id } = useParams<{ id: string }>();
  const [complaint, setComplaint] = useState<ComplaintDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [responseText, setResponseText] = useState("");
  const [extraFile, setExtraFile] = useState<File | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const loadDetail = useCallback(async () => {
    if (!id) return;
    try {
      const data = await apiRequest<ComplaintDetail>(`/complainant/complaints/${id}`);
      setComplaint(data);
      setError(null);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not load complaint.");
    } finally {
      setLoading(false);
    }
  }, [id]);

  useEffect(() => {
    void loadDetail();
  }, [loadDetail]);

  const handleSubmitResponse = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!id || !responseText.trim()) return;
    setSubmitting(true);
    setError(null);
    try {
      await apiRequest(`/complainant/complaints/${id}/responses`, {
        method: "POST",
        body: JSON.stringify({ response_text: responseText }),
      });
      if (extraFile) {
        const fd = new FormData();
        fd.append("file", extraFile);
        await apiUpload(`/complainant/complaints/${id}/attachments`, fd);
      }
      setResponseText("");
      setExtraFile(null);
      await loadDetail();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to submit response.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <PortalLayout
      portalTitle="Complainant Portal"
      portalSubtitle="Complaint Status Tracking & Information Responses"
    >
      <div className="space-y-6">
        <Link
          to="/complainant"
          className="inline-flex items-center gap-1.5 text-xs font-medium text-ink-500 hover:text-forest-700"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          Back to My Complaints
        </Link>

        {loading && <div className="text-sm text-ink-500">Loading complaint details...</div>}
        {error && <ErrorAlert message={error} />}

        {complaint && (
          <>
            <div className="flex flex-col justify-between gap-4 rounded-2xl border border-[#DCE6E0] bg-white p-6 shadow-card sm:flex-row sm:items-center">
              <div>
                <div className="font-mono text-sm font-bold text-forest-700">
                  {complaint.reference_number}
                </div>
                <h1 className="mt-1 text-xl font-bold text-ink-900">{complaint.category}</h1>
                <p className="mt-1 text-xs text-ink-500">
                  {complaint.public_status_message ?? "Pending police verification"}
                </p>
              </div>
              <StatusBadge status={complaint.status} />
            </div>

            <div className="grid gap-6 lg:grid-cols-3">
              {/* Public Status Timeline */}
              <div className="rounded-2xl border border-[#DCE6E0] bg-white p-6 shadow-card lg:col-span-2">
                <h2 className="mb-4 flex items-center gap-2 text-base font-bold text-ink-900">
                  <Clock className="h-4 w-4 text-forest-700" />
                  Approved Status Timeline
                </h2>
                <ol className="space-y-4 border-l-2 border-emerald-200 pl-4">
                  {complaint.status_history.map((h) => (
                    <li key={h.id} className="relative">
                      <span className="absolute -left-[21px] top-1.5 h-2.5 w-2.5 rounded-full bg-forest-700" />
                      <div className="text-xs font-bold text-forest-700">{h.to_status}</div>
                      {h.public_note && (
                        <p className="mt-0.5 text-xs text-ink-700">{h.public_note}</p>
                      )}
                      <div className="mt-0.5 text-[11px] text-ink-500">
                        {new Date(h.created_at).toLocaleString()}
                      </div>
                    </li>
                  ))}
                </ol>
              </div>

              {/* Incident & Attachment Summary */}
              <div className="space-y-6">
                <div className="rounded-2xl border border-[#DCE6E0] bg-white p-6 shadow-card">
                  <h3 className="mb-3 text-sm font-bold text-ink-900">Submitted Details</h3>
                  <dl className="space-y-2.5 text-xs">
                    <div>
                      <dt className="text-ink-500">District / State</dt>
                      <dd className="font-medium text-ink-900">
                        {complaint.district}, {complaint.state}
                      </dd>
                    </div>
                    <div>
                      <dt className="text-ink-500">Incident Time</dt>
                      <dd className="font-medium text-ink-900">
                        {new Date(complaint.incident_datetime).toLocaleString()}
                      </dd>
                    </div>
                    {complaint.amount_lost && (
                      <div>
                        <dt className="text-ink-500">Amount Lost</dt>
                        <dd className="font-medium text-ink-900">INR {complaint.amount_lost}</dd>
                      </div>
                    )}
                    <div>
                      <dt className="text-ink-500">Description</dt>
                      <dd className="mt-1 whitespace-pre-wrap text-ink-700">
                        {complaint.incident_description}
                      </dd>
                    </div>
                  </dl>
                </div>

                <div className="rounded-2xl border border-[#DCE6E0] bg-white p-6 shadow-card">
                  <h3 className="mb-3 flex items-center gap-2 text-sm font-bold text-ink-900">
                    <Paperclip className="h-4 w-4 text-forest-700" />
                    Uploaded Attachments ({complaint.attachments.length})
                  </h3>
                  {complaint.attachments.length === 0 ? (
                    <p className="text-xs text-ink-500">No files attached.</p>
                  ) : (
                    <ul className="space-y-2 text-xs">
                      {complaint.attachments.map((att) => (
                        <li
                          key={att.id}
                          className="rounded-xl border border-[#DCE6E0] bg-forest-50/50 p-2.5"
                        >
                          <div className="font-semibold text-ink-900">{att.original_filename}</div>
                          <div className="mt-0.5 font-mono text-[10px] text-ink-500">
                            SHA-256: {att.sha256_hash.slice(0, 20)}...
                          </div>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              </div>
            </div>

            {/* Information Requests & Complainant Response */}
            {(complaint.information_requests.length > 0 ||
              complaint.status === "INFORMATION_REQUESTED") && (
              <div className="rounded-2xl border border-amber-300 bg-amber-50/50 p-6 shadow-card">
                <h3 className="mb-3 text-base font-bold text-amber-900">
                  Additional Information Requested by Officer
                </h3>
                <div className="mb-4 space-y-2">
                  {complaint.information_requests.map((req) => (
                    <div
                      key={req.id}
                      className="rounded-xl border border-amber-200 bg-white p-3.5 text-xs"
                    >
                      <div className="font-semibold text-ink-900">{req.question_text}</div>
                      <div className="mt-1 text-[11px] text-ink-500">
                        Requested {new Date(req.created_at).toLocaleString()} •{" "}
                        {req.is_resolved ? "Responded" : "Awaiting your response"}
                      </div>
                    </div>
                  ))}
                </div>

                {complaint.responses.length > 0 && (
                  <div className="mb-4 space-y-2">
                    <div className="text-xs font-semibold text-ink-700">Your Responses:</div>
                    {complaint.responses.map((r) => (
                      <div
                        key={r.id}
                        className="rounded-xl border border-[#DCE6E0] bg-white p-3 text-xs text-ink-900"
                      >
                        <p>{r.response_text}</p>
                        <div className="mt-1 text-[10px] text-ink-500">
                          {new Date(r.created_at).toLocaleString()}
                        </div>
                      </div>
                    ))}
                  </div>
                )}

                {complaint.status !== "REJECTED_CLOSED" && (
                  <form onSubmit={handleSubmitResponse} className="space-y-3">
                    <textarea
                      required
                      minLength={3}
                      rows={3}
                      value={responseText}
                      onChange={(e) => setResponseText(e.target.value)}
                      placeholder="Provide the requested details here..."
                      className="w-full rounded-xl border border-[#DCE6E0] bg-white px-3.5 py-2.5 text-sm text-ink-900 outline-none focus:border-forest-700"
                    />
                    <div className="flex flex-wrap items-center justify-between gap-3">
                      <input
                        type="file"
                        accept=".png,.jpg,.jpeg,.pdf,.txt,.csv,.eml"
                        onChange={(e) => setExtraFile(e.target.files?.[0] ?? null)}
                        className="text-xs text-ink-500"
                      />
                      <button
                        type="submit"
                        disabled={submitting}
                        className="inline-flex items-center gap-1.5 rounded-xl bg-forest-700 px-5 py-2 text-xs font-semibold text-white hover:bg-forest-600 disabled:opacity-50"
                      >
                        <Send className="h-3.5 w-3.5" />
                        {submitting ? "Sending..." : "Submit Response"}
                      </button>
                    </div>
                  </form>
                )}
              </div>
            )}
          </>
        )}
      </div>
    </PortalLayout>
  );
}
