import React, { useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ArrowLeft, ArrowRight, CheckCircle2, Upload, FileText, ShieldCheck } from "lucide-react";
import {
  ApiError,
  apiRequest,
  apiUpload,
  COMPLAINT_CATEGORIES,
  ComplaintDetail,
} from "../api/client";
import { useAuth } from "../auth/AuthContext";
import { ErrorAlert } from "../components/UiPrimitives";
import { PortalLayout } from "../layouts/PortalLayout";

const WIZARD_STEPS = [
  "1. Category",
  "2. Incident Details",
  "3. Suspect Contacts",
  "4. Financial Loss",
  "5. Documents",
  "6. Review & Submit",
];

export function NewComplaintPage() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const idempotencyKey = useMemo(() => crypto.randomUUID(), []);
  const [step, setStep] = useState(0);

  // Step 1
  const [category, setCategory] = useState<string>(COMPLAINT_CATEGORIES[0]);

  // Step 2
  const [incidentDatetime, setIncidentDatetime] = useState("");
  const [address, setAddress] = useState("");
  const [district, setDistrict] = useState("Theni");
  const [stateName, setStateName] = useState("Tamil Nadu");
  const [incidentDescription, setIncidentDescription] = useState("");

  // Step 3
  const [suspectedIdentifiers, setSuspectedIdentifiers] = useState("");

  // Step 4
  const [amountLost, setAmountLost] = useState("");
  const [transactionId, setTransactionId] = useState("");
  const [bankName, setBankName] = useState("");
  const [accountOrUpi, setAccountOrUpi] = useState("");

  // Step 5
  const [files, setFiles] = useState<File[]>([]);

  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [submittedComplaint, setSubmittedComplaint] = useState<ComplaintDetail | null>(null);

  const canProceed = () => {
    setError(null);
    if (step === 1) {
      if (!incidentDatetime) {
        setError("Please select the approximate date and time of the incident.");
        return false;
      }
      if (address.trim().length < 5) {
        setError("Please enter your address (at least 5 characters).");
        return false;
      }
      if (incidentDescription.trim().length < 15) {
        setError("Please describe what happened (at least 15 characters).");
        return false;
      }
    }
    return true;
  };

  const handleNext = () => {
    if (canProceed()) setStep((s) => Math.min(WIZARD_STEPS.length - 1, s + 1));
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!canProceed()) return;
    setSubmitting(true);
    try {
      const created = await apiRequest<ComplaintDetail>("/complainant/complaints", {
        method: "POST",
        body: JSON.stringify({
          address,
          district,
          state: stateName,
          category,
          incident_datetime: new Date(incidentDatetime).toISOString(),
          incident_description: incidentDescription,
          amount_lost: amountLost ? Number(amountLost) : null,
          transaction_id: transactionId || null,
          bank_name: bankName || null,
          account_or_upi: accountOrUpi || null,
          suspected_identifiers: suspectedIdentifiers || null,
          idempotency_key: idempotencyKey,
        }),
      });

      for (const file of files) {
        const fd = new FormData();
        fd.append("file", file);
        await apiUpload(`/complainant/complaints/${created.id}/attachments`, fd);
      }

      setSubmittedComplaint(created);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to submit complaint.");
    } finally {
      setSubmitting(false);
    }
  };

  if (submittedComplaint) {
    return (
      <PortalLayout
        portalTitle="Complainant Portal"
        portalSubtitle="Complaint Submission Confirmation"
      >
        <div className="mx-auto max-w-xl rounded-2xl border border-emerald-200 bg-white p-8 text-center shadow-card">
          <CheckCircle2 className="mx-auto mb-4 h-12 w-12 text-forest-700" />
          <h2 className="text-2xl font-bold text-ink-900">Complaint Submitted</h2>
          <p className="mt-2 text-xs leading-relaxed text-ink-500">
            Your complaint has been recorded with status <strong>SUBMITTED</strong> and is awaiting
            police verification. Note: a submitted complaint is not automatically an FIR or active
            investigation case.
          </p>
          <div className="my-6 rounded-xl border border-[#DCE6E0] bg-forest-50 p-4">
            <div className="text-xs font-medium text-ink-500">Complaint Reference Number</div>
            <div className="mt-1 font-mono text-xl font-bold text-forest-700">
              {submittedComplaint.reference_number}
            </div>
          </div>
          <p className="mb-6 text-xs text-ink-700">
            <strong>What happens next:</strong> An authorised officer will review your submission and
            may request additional details or accept it for formal investigation.
          </p>
          <div className="flex flex-wrap justify-center gap-3">
            <Link
              to={`/complainant/complaints/${submittedComplaint.id}`}
              className="rounded-xl bg-forest-700 px-5 py-2.5 text-sm font-semibold text-white hover:bg-forest-600"
            >
              Track Complaint
            </Link>
            <Link
              to="/complainant"
              className="rounded-xl border border-[#DCE6E0] bg-white px-5 py-2.5 text-sm font-medium text-ink-900 hover:border-forest-500"
            >
              Back to Dashboard
            </Link>
            <button
              type="button"
              onClick={async () => {
                await logout();
                navigate("/police/login");
              }}
              className="inline-flex items-center gap-1.5 rounded-xl border border-forest-700/30 bg-forest-50 px-5 py-2.5 text-sm font-semibold text-forest-900 transition hover:bg-forest-100"
            >
              <ShieldCheck className="h-4 w-4 text-forest-700" />
              Switch to Officer / Admin Portal
            </button>
          </div>
        </div>
      </PortalLayout>
    );
  }

  return (
    <PortalLayout
      portalTitle="Complainant Portal"
      portalSubtitle="Guided 6-step cybercrime complaint submission"
    >
      <div className="mx-auto max-w-3xl space-y-6">
        <Link
          to="/complainant"
          className="inline-flex items-center gap-1.5 text-xs font-medium text-ink-500 hover:text-forest-700"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          Back to My Complaints
        </Link>

        {/* Progress Indicator */}
        <div className="rounded-2xl border border-[#DCE6E0] bg-white p-4 shadow-card">
          <div className="grid grid-cols-3 gap-2 sm:grid-cols-6">
            {WIZARD_STEPS.map((label, idx) => (
              <button
                key={label}
                type="button"
                onClick={() => idx < step && setStep(idx)}
                className={`rounded-xl px-2.5 py-2 text-center text-[11px] font-semibold transition ${
                  idx === step
                    ? "bg-forest-900 text-white"
                    : idx < step
                      ? "bg-forest-100 text-forest-700"
                      : "bg-forest-50 text-ink-500"
                }`}
              >
                {label}
              </button>
            ))}
          </div>
        </div>

        {error && <ErrorAlert message={error} />}

        <form
          onSubmit={handleSubmit}
          className="rounded-2xl border border-[#DCE6E0] bg-white p-6 shadow-card"
        >
          {step === 0 && (
            <div className="space-y-4">
              <div>
                <h2 className="text-lg font-bold text-ink-900">Step 1 — Select Complaint Category</h2>
                <p className="text-xs text-ink-500">
                  Choose the category that best describes the cybercrime incident.
                </p>
              </div>
              <div className="grid gap-3 sm:grid-cols-2">
                {COMPLAINT_CATEGORIES.map((cat) => (
                  <button
                    key={cat}
                    type="button"
                    onClick={() => setCategory(cat)}
                    className={`rounded-xl border p-4 text-left text-sm font-semibold transition ${
                      category === cat
                        ? "border-forest-700 bg-forest-100 text-forest-900"
                        : "border-[#DCE6E0] bg-white text-ink-700 hover:border-forest-500/50"
                    }`}
                  >
                    {cat}
                  </button>
                ))}
              </div>
            </div>
          )}

          {step === 1 && (
            <div className="space-y-4">
              <div>
                <h2 className="text-lg font-bold text-ink-900">Step 2 — Incident &amp; Contact Details</h2>
                <p className="text-xs text-ink-500">
                  Your name ({user?.full_name}), email ({user?.email}), and phone are pre-filled from
                  your verified profile.
                </p>
              </div>
              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <label className="mb-1 block text-xs font-semibold text-ink-700">
                    Incident Date &amp; Approximate Time
                  </label>
                  <input
                    type="datetime-local"
                    required
                    value={incidentDatetime}
                    onChange={(e) => setIncidentDatetime(e.target.value)}
                    className="w-full rounded-xl border border-[#DCE6E0] bg-forest-50/40 px-3 py-2 text-sm outline-none focus:border-forest-700"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-ink-700">District</label>
                  <input
                    type="text"
                    required
                    value={district}
                    onChange={(e) => setDistrict(e.target.value)}
                    className="w-full rounded-xl border border-[#DCE6E0] bg-forest-50/40 px-3 py-2 text-sm outline-none focus:border-forest-700"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-ink-700">State</label>
                  <input
                    type="text"
                    required
                    value={stateName}
                    onChange={(e) => setStateName(e.target.value)}
                    className="w-full rounded-xl border border-[#DCE6E0] bg-forest-50/40 px-3 py-2 text-sm outline-none focus:border-forest-700"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-ink-700">Address</label>
                  <input
                    type="text"
                    required
                    value={address}
                    onChange={(e) => setAddress(e.target.value)}
                    placeholder="Door No, Street, Locality (synthetic)"
                    className="w-full rounded-xl border border-[#DCE6E0] bg-forest-50/40 px-3 py-2 text-sm outline-none focus:border-forest-700"
                  />
                </div>
                <div className="sm:col-span-2">
                  <label className="mb-1 block text-xs font-semibold text-ink-700">
                    What Happened? (Chronological Description)
                  </label>
                  <textarea
                    required
                    rows={4}
                    value={incidentDescription}
                    onChange={(e) => setIncidentDescription(e.target.value)}
                    placeholder="Describe how the caller/website contacted you and what happened..."
                    className="w-full rounded-xl border border-[#DCE6E0] bg-forest-50/40 px-3 py-2 text-sm outline-none focus:border-forest-700"
                  />
                </div>
              </div>
            </div>
          )}

          {step === 2 && (
            <div className="space-y-4">
              <div>
                <h2 className="text-lg font-bold text-ink-900">
                  Step 3 — Suspect / Contact Information (Optional)
                </h2>
                <p className="text-xs text-ink-500">
                  Enter any phone numbers, email addresses, websites, or social media handles used
                  to contact you.
                </p>
              </div>
              <textarea
                rows={4}
                value={suspectedIdentifiers}
                onChange={(e) => setSuspectedIdentifiers(e.target.value)}
                placeholder="e.g. +91-90000-11111, fake-portal.example, WhatsApp handle..."
                className="w-full rounded-xl border border-[#DCE6E0] bg-forest-50/40 px-3 py-2.5 text-sm outline-none focus:border-forest-700"
              />
            </div>
          )}

          {step === 3 && (
            <div className="space-y-4">
              <div>
                <h2 className="text-lg font-bold text-ink-900">
                  Step 4 — Financial Loss Details (Optional)
                </h2>
                <p className="text-xs text-ink-500">
                  If money was transferred, provide transaction details so officers can verify them.
                </p>
              </div>
              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <label className="mb-1 block text-xs font-semibold text-ink-700">
                    Amount Lost (INR)
                  </label>
                  <input
                    type="number"
                    min="0"
                    step="0.01"
                    value={amountLost}
                    onChange={(e) => setAmountLost(e.target.value)}
                    placeholder="e.g. 50000"
                    className="w-full rounded-xl border border-[#DCE6E0] bg-forest-50/40 px-3 py-2 text-sm outline-none focus:border-forest-700"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-ink-700">
                    Transaction ID / UTR
                  </label>
                  <input
                    type="text"
                    value={transactionId}
                    onChange={(e) => setTransactionId(e.target.value)}
                    placeholder="e.g. UTR-SYNTH-1001"
                    className="w-full rounded-xl border border-[#DCE6E0] bg-forest-50/40 px-3 py-2 text-sm outline-none focus:border-forest-700"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-ink-700">Bank Name</label>
                  <input
                    type="text"
                    value={bankName}
                    onChange={(e) => setBankName(e.target.value)}
                    className="w-full rounded-xl border border-[#DCE6E0] bg-forest-50/40 px-3 py-2 text-sm outline-none focus:border-forest-700"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-ink-700">
                    Beneficiary Account / UPI ID
                  </label>
                  <input
                    type="text"
                    value={accountOrUpi}
                    onChange={(e) => setAccountOrUpi(e.target.value)}
                    className="w-full rounded-xl border border-[#DCE6E0] bg-forest-50/40 px-3 py-2 text-sm outline-none focus:border-forest-700"
                  />
                </div>
              </div>
            </div>
          )}

          {step === 4 && (
            <div className="space-y-4">
              <div>
                <h2 className="text-lg font-bold text-ink-900">
                  Step 5 — Supporting Documents (Optional)
                </h2>
                <p className="text-xs text-ink-500">
                  Attach screenshots, bank receipts, or emails (PNG, JPG, PDF, TXT, CSV, EML, max 10
                  MB each). Files are hashed with SHA-256 and stored privately.
                </p>
              </div>
              <label className="flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed border-[#C7D8CE] bg-forest-50/60 p-8 text-center hover:border-forest-700">
                <Upload className="mb-2 h-7 w-7 text-forest-700" />
                <span className="text-xs font-semibold text-ink-900">
                  Click to choose supporting files
                </span>
                <input
                  type="file"
                  multiple
                  accept=".png,.jpg,.jpeg,.pdf,.txt,.csv,.eml"
                  onChange={(e) => setFiles(Array.from(e.target.files ?? []))}
                  className="hidden"
                />
              </label>
              {files.length > 0 && (
                <ul className="space-y-1.5 text-xs text-ink-700">
                  {files.map((f, idx) => (
                    <li key={idx} className="flex items-center gap-2">
                      <FileText className="h-3.5 w-3.5 text-forest-700" />
                      <span>{f.name}</span>
                      <span className="text-ink-500">({Math.ceil(f.size / 1024)} KB)</span>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )}

          {step === 5 && (
            <div className="space-y-4">
              <div>
                <h2 className="text-lg font-bold text-ink-900">Step 6 — Review &amp; Submit</h2>
                <p className="text-xs text-ink-500">
                  Verify your complaint details below before submitting.
                </p>
              </div>
              <dl className="grid gap-3 rounded-xl border border-[#DCE6E0] bg-forest-50/60 p-4 text-xs sm:grid-cols-2">
                <div>
                  <dt className="text-ink-500">Category</dt>
                  <dd className="font-semibold text-ink-900">{category}</dd>
                </div>
                <div>
                  <dt className="text-ink-500">Incident Time</dt>
                  <dd className="font-semibold text-ink-900">{incidentDatetime || "—"}</dd>
                </div>
                <div>
                  <dt className="text-ink-500">Location</dt>
                  <dd className="font-semibold text-ink-900">
                    {address}, {district}, {stateName}
                  </dd>
                </div>
                <div>
                  <dt className="text-ink-500">Amount Lost</dt>
                  <dd className="font-semibold text-ink-900">
                    {amountLost ? `INR ${amountLost}` : "Not specified"}
                  </dd>
                </div>
                <div className="sm:col-span-2">
                  <dt className="text-ink-500">Description</dt>
                  <dd className="mt-0.5 text-ink-900">{incidentDescription}</dd>
                </div>
                <div className="sm:col-span-2">
                  <dt className="text-ink-500">Attachments</dt>
                  <dd className="font-semibold text-ink-900">{files.length} file(s) selected</dd>
                </div>
              </dl>
            </div>
          )}

          {/* Wizard Controls */}
          <div className="mt-6 flex items-center justify-between border-t border-[#E6EFEA] pt-4">
            <button
              type="button"
              disabled={step === 0}
              onClick={() => setStep((s) => Math.max(0, s - 1))}
              className="inline-flex items-center gap-1.5 rounded-xl border border-[#DCE6E0] bg-white px-4 py-2 text-xs font-semibold text-ink-700 disabled:opacity-40"
            >
              <ArrowLeft className="h-3.5 w-3.5" />
              Previous
            </button>

            {step < WIZARD_STEPS.length - 1 ? (
              <button
                type="button"
                onClick={handleNext}
                className="inline-flex items-center gap-1.5 rounded-xl bg-forest-700 px-5 py-2 text-xs font-semibold text-white hover:bg-forest-600"
              >
                Next Step
                <ArrowRight className="h-3.5 w-3.5" />
              </button>
            ) : (
              <button
                type="submit"
                disabled={submitting}
                className="inline-flex items-center gap-2 rounded-xl bg-forest-700 px-6 py-2.5 text-xs font-semibold text-white hover:bg-forest-600 disabled:opacity-50"
              >
                {submitting ? "Submitting..." : "Submit Complaint"}
              </button>
            )}
          </div>
        </form>
      </div>
    </PortalLayout>
  );
}
