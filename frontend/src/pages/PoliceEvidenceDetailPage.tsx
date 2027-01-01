import React, { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ArrowLeft, CheckCircle, Copy, Download, Send, ShieldCheck } from "lucide-react";
import {
  ApiError,
  apiRequest,
  CaseDetailData,
  EvidenceChainEventItem,
  EvidenceDetailData,
} from "../api/client";
import { useAuth } from "../auth/AuthContext";
import { ErrorAlert, InfoTooltip, PageHeader, SuccessAlert } from "../components/UiPrimitives";
import { PortalLayout } from "../layouts/PortalLayout";

export function PoliceEvidenceDetailPage() {
  const { id } = useParams<{ id: string }>();
  const { user } = useAuth();
  const [evidence, setEvidence] = useState<EvidenceDetailData | null>(null);
  const [chain, setChain] = useState<EvidenceChainEventItem[]>([]);
  const [caseDetail, setCaseDetail] = useState<CaseDetailData | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);

  const [wcPurpose, setWcPurpose] = useState("");
  const [transferToOfficer, setTransferToOfficer] = useState("");
  const [transferReason, setTransferReason] = useState("");
  const [reviewNote, setReviewNote] = useState("");

  const loadData = useCallback(async () => {
    if (!id) return;
    try {
      const [ev, ch] = await Promise.all([
        apiRequest<EvidenceDetailData>(`/police/evidence/${id}`),
        apiRequest<EvidenceChainEventItem[]>(`/police/evidence/${id}/chain-of-custody`),
      ]);
      setEvidence(ev);
      setChain(ch);
      const cd = await apiRequest<CaseDetailData>(`/police/cases/${ev.case_id}`);
      setCaseDetail(cd);
      setError(null);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load evidence details.");
    }
  }, [id]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const handleVerifyIntegrity = async () => {
    if (!id) return;
    setError(null);
    setFeedback(null);
    try {
      const res = await apiRequest<{ status: string; explanation: string }>(`/police/evidence/${id}/verify-integrity`, {
        method: "POST",
      });
      setFeedback(`${res.status}: ${res.explanation}`);
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Integrity verification failed.");
    }
  };

  const handleEvidenceReview = async (status: "REVIEWED" | "REQUIRES_FOLLOW_UP") => {
    if (!id) return;
    setError(null); setFeedback(null);
    try {
      await apiRequest(`/police/evidence/${id}/review`, {method:"PATCH", body:JSON.stringify({status,note:reviewNote.trim()||null})});
      setFeedback(`Evidence review recorded: ${status}. This is separate from hash integrity verification.`);
      await loadData();
    } catch (err) { setError(err instanceof ApiError ? err.message : "Evidence review could not be saved."); }
  };

  const handleCreateWorkingCopy = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!id || !wcPurpose.trim()) return;
    setError(null);
    setFeedback(null);
    try {
      await apiRequest(`/police/evidence/${id}/working-copy`, {
        method: "POST",
        body: JSON.stringify({ purpose: wcPurpose }),
      });
      setWcPurpose("");
      setFeedback("Separate working copy created; original remains untouched.");
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to create working copy.");
    }
  };

  const handleTransfer = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!id || !transferToOfficer || !transferReason.trim()) return;
    setError(null);
    setFeedback(null);
    try {
      await apiRequest(`/police/evidence/${id}/transfer`, {
        method: "POST",
        body: JSON.stringify({ to_officer_id: transferToOfficer, reason: transferReason }),
      });
      setTransferReason("");
      setFeedback("Transfer initiated; awaiting recipient acknowledgement.");
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to initiate transfer.");
    }
  };

  const handleAcknowledge = async (transferId: string) => {
    setError(null);
    setFeedback(null);
    try {
      await apiRequest(`/police/evidence/transfers/${transferId}/acknowledge`, {
        method: "POST",
        body: JSON.stringify({ remarks: "Custody transfer acknowledged." }),
      });
      setFeedback("Evidence transfer acknowledged.");
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Acknowledgement failed.");
    }
  };

  const otherAssignedOfficers =
    caseDetail?.assignments.filter((a) => a.is_active && a.io_user_id !== user?.id) ?? [];

  return (
    <PortalLayout
      portalTitle="Evidence Vault"
      portalSubtitle="Integrity Verification, Working Copies & Chain of Custody"
    >
      <div className="space-y-6">
        <PageHeader
          title={evidence ? `${evidence.evidence_number} — ${evidence.title}` : "Evidence Detail"}
          description="Verify SHA-256 cryptographic integrity, create working copies, and inspect the append-only chain of custody."
          actions={
            evidence && (
              <>
                <Link
                  to={`/police/cases/${evidence.case_id}`}
                  className="inline-flex items-center gap-1.5 rounded-xl border border-[#DCE6E0] bg-white px-3.5 py-2 text-xs font-semibold text-ink-900 hover:bg-forest-50"
                >
                  <ArrowLeft className="h-3.5 w-3.5" />
                  Back to Case
                </Link>
                <a
                  href={`/api/v1/police/evidence/${evidence.id}/download`}
                  className="inline-flex items-center gap-1.5 rounded-xl border border-[#DCE6E0] bg-white px-3.5 py-2 text-xs font-semibold text-ink-900 hover:bg-forest-50"
                >
                  <Download className="h-3.5 w-3.5" />
                  Download Original
                </a>
                <Link
                  to={`/police/evidence/${evidence.id}/process`}
                  className="inline-flex items-center gap-1.5 rounded-xl border border-forest-700 bg-forest-100 px-3.5 py-2 text-xs font-semibold text-forest-900 hover:bg-forest-500/20"
                >
                  Parse &amp; Normalise
                </Link>
                <button
                  type="button"
                  onClick={handleVerifyIntegrity}
                  className="inline-flex items-center gap-1.5 rounded-xl bg-forest-700 px-3.5 py-2 text-xs font-semibold text-white hover:bg-forest-900"
                >
                  <ShieldCheck className="h-3.5 w-3.5" />
                  Verify SHA-256 Integrity
                </button>
              </>
            )
          }
        />

        {error && <ErrorAlert message={error} />}
        {feedback && <SuccessAlert message={feedback} />}

        {evidence && (
          <div className="grid gap-6 lg:grid-cols-2">
            <section className="rounded-2xl border border-[#DCE6E0] bg-white p-5 shadow-card lg:col-span-2">
              <div className="flex flex-wrap items-start justify-between gap-4"><div><h2 className="text-sm font-bold">Investigator evidence review</h2><p className="mt-1 text-xs text-ink-600">Review status is a human workflow decision. It does not verify file integrity.</p><p className="mt-2 text-xs">Status: <b>{evidence.review_status.replace(/_/g, " ")}</b>{evidence.reviewed_at && <span className="ml-2 text-ink-500">{new Date(evidence.reviewed_at).toLocaleString()}</span>}</p>{evidence.review_note && <p className="mt-1 text-xs text-ink-600">{evidence.review_note}</p>}</div><div className="flex flex-wrap gap-2"><button type="button" onClick={()=>void handleEvidenceReview("REVIEWED")} className="rounded-lg bg-forest-700 px-3 py-2 text-xs font-semibold text-white">Mark reviewed</button><button type="button" onClick={()=>void handleEvidenceReview("REQUIRES_FOLLOW_UP")} className="rounded-lg border border-amber-300 bg-amber-50 px-3 py-2 text-xs font-semibold text-amber-900">Needs follow-up</button></div></div><textarea value={reviewNote} onChange={(event)=>setReviewNote(event.target.value)} rows={2} maxLength={2000} placeholder="Investigator review note (required for follow-up)" className="mt-3 w-full rounded-lg border border-[#DCE6E0] p-2 text-xs" />
            </section>
            {/* Metadata & Integrity Checks */}
            <div className="space-y-6">
              <div className="rounded-2xl border border-[#DCE6E0] bg-white p-6 shadow-card">
                <h3 className="mb-3 text-sm font-bold text-ink-900">Original Evidence Metadata</h3>
                <dl className="space-y-2.5 text-xs">
                  <div>
                    <dt className="text-ink-500">Category / File</dt>
                    <dd className="font-medium text-ink-900">
                      {evidence.category} / {evidence.evidence_type} • {evidence.original_filename} (
                      {Math.ceil(evidence.file_size_bytes / 1024)} KB)
                    </dd>
                  </div>
                  <div>
                    <dt className="text-ink-500">Recorded Original SHA-256</dt>
                    <dd className="break-all font-mono text-forest-700">
                      {evidence.original_sha256}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-ink-500">Source Organisation</dt>
                    <dd className="text-ink-900">{evidence.source_organization}</dd>
                  </div>
                  <div>
                    <dt className="text-ink-500">Receiving Officer</dt>
                    <dd className="text-ink-900">{evidence.receiving_officer_name}</dd>
                  </div>
                  <div>
                    <dt className="text-ink-500">Description</dt>
                    <dd className="text-ink-700">{evidence.description}</dd>
                  </div>
                </dl>
              </div>

              <div className="rounded-2xl border border-[#DCE6E0] bg-white p-6 shadow-card">
                <h3 className="mb-3 text-sm font-bold text-ink-900">
                  Integrity Verification History ({evidence.integrity_checks.length})
                </h3>
                <p className="mb-2 break-all font-mono text-[10px] text-ink-500">Original SHA-256: {evidence.original_sha256}</p>
                {evidence.integrity_checks.length === 0 ? (
                  <p className="text-xs text-ink-500">No verification checks run yet.</p>
                ) : (
                  <ul className="space-y-2 text-xs">
                    {evidence.integrity_checks.map((chk) => (
                      <li
                        key={chk.id}
                        className="rounded-xl border border-[#DCE6E0] bg-forest-50 p-3"
                      >
                        <span
                          className={`font-bold ${
                            chk.status === "VERIFIED" ? "text-forest-700" : "text-rose-700"
                          }`}
                        >
                          {chk.status === "VERIFIED" ? "Verified" : chk.status === "INTEGRITY_MISMATCH" ? "Integrity mismatch" : "Verification unavailable"}
                        </span>
                        <div className="mt-0.5 text-[10px] text-ink-500">
                          {new Date(chk.checked_at).toLocaleString()}
                        </div>
                        <p className="mt-1 text-ink-700">{chk.explanation}</p>
                        <p className="mt-1 break-all font-mono text-[10px] text-ink-500">Current SHA-256: {chk.current_sha256 ?? "Unavailable"}</p>
                      </li>
                    ))}
                  </ul>
                )}
              </div>

              {/* Working Copies */}
              <div className="rounded-2xl border border-[#DCE6E0] bg-white p-6 shadow-card">
                <h3 className="mb-3 flex items-center gap-2 text-sm font-bold text-ink-900">
                  <Copy className="h-4 w-4 text-forest-700" />
                  Working Copies ({evidence.working_copies.length})
                  <InfoTooltip text="Working copies let analysts inspect or transform data without ever touching the original evidence file." />
                </h3>
                <form onSubmit={handleCreateWorkingCopy} className="mb-3 flex gap-2">
                  <input
                    type="text"
                    required
                    minLength={3}
                    value={wcPurpose}
                    onChange={(e) => setWcPurpose(e.target.value)}
                    placeholder="Purpose (e.g. Manual inspection)"
                    className="w-full rounded-xl border border-[#DCE6E0] bg-forest-50 px-3 py-2 text-xs text-ink-900 outline-none focus:border-forest-700"
                  />
                  <button
                    type="submit"
                    className="shrink-0 rounded-xl bg-forest-700 px-3.5 py-2 text-xs font-semibold text-white hover:bg-forest-900"
                  >
                    Create Copy
                  </button>
                </form>
                <ul className="space-y-2 text-xs">
                  {evidence.working_copies.map((wc) => (
                    <li key={wc.id} className="rounded-xl border border-[#DCE6E0] bg-forest-50 p-3">
                      <div className="font-semibold text-ink-900">{wc.purpose}</div>
                      <div className="mt-0.5 font-mono text-[10px] text-ink-500">
                        SHA-256: {wc.working_sha256.slice(0, 24)}...
                      </div>
                    </li>
                  ))}
                </ul>
              </div>
            </div>

            {/* Custody Transfers & Append-Only Chain of Custody */}
            <div className="space-y-6">
              <div className="rounded-2xl border border-[#DCE6E0] bg-white p-6 shadow-card">
                <h3 className="mb-3 flex items-center gap-2 text-sm font-bold text-ink-900">
                  <Send className="h-4 w-4 text-amber-600" />
                  Evidence Custody Transfers
                </h3>
                {otherAssignedOfficers.length > 0 ? (
                  <form onSubmit={handleTransfer} className="mb-4 space-y-2">
                    <select
                      required
                      value={transferToOfficer}
                      onChange={(e) => setTransferToOfficer(e.target.value)}
                      className="w-full rounded-xl border border-[#DCE6E0] bg-forest-50 px-3 py-2 text-xs text-ink-900 outline-none focus:border-forest-700"
                    >
                      <option value="">Select recipient officer assigned to case...</option>
                      {otherAssignedOfficers.map((a) => (
                        <option key={a.io_user_id} value={a.io_user_id}>
                          {a.io_full_name} ({a.io_email})
                        </option>
                      ))}
                    </select>
                    <input
                      type="text"
                      required
                      minLength={3}
                      value={transferReason}
                      onChange={(e) => setTransferReason(e.target.value)}
                      placeholder="Transfer reason..."
                      className="w-full rounded-xl border border-[#DCE6E0] bg-forest-50 px-3 py-2 text-xs text-ink-900 outline-none focus:border-forest-700"
                    />
                    <button
                      type="submit"
                      className="w-full rounded-xl border border-amber-200 bg-amber-50 py-2 text-xs font-semibold text-amber-900 hover:bg-amber-100"
                    >
                      Initiate Custody Transfer
                    </button>
                  </form>
                ) : (
                  <p className="mb-3 text-xs text-ink-500">
                    Assign another IO to this case (via Admin) to enable custody transfers.
                  </p>
                )}

                <ul className="space-y-2 text-xs">
                  {evidence.transfers.map((t) => (
                    <li key={t.id} className="rounded-xl border border-[#DCE6E0] bg-forest-50 p-3">
                      <div className="flex items-center justify-between">
                        <span className="font-semibold text-forest-700">{t.status}</span>
                        {t.status === "PENDING_ACKNOWLEDGEMENT" && t.to_officer_id === user?.id && (
                          <button
                            type="button"
                            onClick={() => handleAcknowledge(t.id)}
                            className="inline-flex items-center gap-1 rounded-lg bg-forest-700 px-2.5 py-1 text-[11px] font-semibold text-white hover:bg-forest-900"
                          >
                            <CheckCircle className="h-3 w-3" />
                            Acknowledge
                          </button>
                        )}
                      </div>
                      <p className="mt-1 text-ink-700">{t.reason}</p>
                    </li>
                  ))}
                </ul>
              </div>

              <div className="rounded-2xl border border-[#DCE6E0] bg-white p-6 shadow-card">
                <h3 className="mb-4 text-sm font-bold text-ink-900">
                  Append-Only Chain of Custody ({chain.length})
                </h3>
                <ol className="space-y-3 border-l-2 border-forest-100 pl-4 text-xs">
                  {chain.map((ev) => (
                    <li key={ev.id} className="relative">
                      <span className="absolute -left-[21px] top-1.5 h-2.5 w-2.5 rounded-full bg-forest-700 ring-2 ring-white" />
                      <div className="font-bold text-forest-900">{ev.event_type}</div>
                      <p className="text-ink-700">{ev.action_description}</p>
                      <div className="text-[10px] text-ink-500">
                        {new Date(ev.created_at).toLocaleString()}
                      </div>
                    </li>
                  ))}
                </ol>
              </div>
            </div>
          </div>
        )}
      </div>
    </PortalLayout>
  );
}
