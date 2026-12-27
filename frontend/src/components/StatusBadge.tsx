import { ComplaintStatus } from "../api/client";

const STATUS_META: Record<ComplaintStatus, { label: string; classes: string }> = {
  SUBMITTED: {
    label: "Submitted",
    classes: "border-sky-200 bg-sky-50 text-sky-800",
  },
  UNDER_REVIEW: {
    label: "Under Review",
    classes: "border-indigo-200 bg-indigo-50 text-indigo-800",
  },
  INFORMATION_REQUESTED: {
    label: "Action Required",
    classes: "border-amber-300 bg-amber-50 text-amber-800",
  },
  INFORMATION_RECEIVED: {
    label: "Information Received",
    classes: "border-teal-200 bg-teal-50 text-teal-800",
  },
  ACCEPTED_FOR_INVESTIGATION: {
    label: "Accepted for Investigation",
    classes: "border-emerald-300 bg-forest-100 text-forest-700",
  },
  REJECTED_CLOSED: {
    label: "Rejected / Closed",
    classes: "border-rose-200 bg-rose-50 text-rose-800",
  },
};

export function StatusBadge({ status }: { status: ComplaintStatus }) {
  const meta = STATUS_META[status] ?? {
    label: status,
    classes: "border-slate-200 bg-slate-100 text-slate-700",
  };
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-[11px] font-semibold ${meta.classes}`}
    >
      {meta.label}
    </span>
  );
}
