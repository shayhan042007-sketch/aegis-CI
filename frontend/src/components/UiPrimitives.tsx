import React from "react";
import { Link } from "react-router-dom";
import { AlertCircle, CheckCircle2, HelpCircle, Info } from "lucide-react";

export function InfoTooltip({ text }: { text: string }) {
  return (
    <span className="group relative inline-flex items-center align-middle">
      <HelpCircle className="h-3.5 w-3.5 cursor-help text-ink-500 hover:text-forest-700" />
      <span className="pointer-events-none absolute bottom-full left-1/2 z-30 mb-1.5 hidden w-60 -translate-x-1/2 rounded-lg bg-forest-950 px-2.5 py-1.5 text-[11px] font-normal leading-snug text-white shadow-lg group-hover:block">
        {text}
      </span>
    </span>
  );
}

export function PageHeader({
  title,
  description,
  actions,
}: {
  title: string;
  description: string;
  actions?: React.ReactNode;
}) {
  return (
    <div className="flex flex-col justify-between gap-4 rounded-2xl border border-[#DCE6E0] bg-white p-6 shadow-card sm:flex-row sm:items-center">
      <div>
        <h1 className="text-xl font-bold tracking-tight text-ink-900">{title}</h1>
        <p className="mt-1 text-sm text-ink-500">{description}</p>
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2.5">{actions}</div>}
    </div>
  );
}

export function StatCard({
  label,
  value,
  hint,
  accent = "default",
}: {
  label: string;
  value: string | number;
  hint?: string;
  accent?: "default" | "forest" | "amber" | "red";
}) {
  const styles = {
    default: "border-[#DCE6E0] bg-white text-ink-900",
    forest: "border-forest-900 bg-forest-900 text-white",
    amber: "border-amber-200 bg-amber-50/70 text-amber-900",
    red: "border-rose-200 bg-rose-50/70 text-rose-900",
  }[accent];

  const labelColor = accent === "forest" ? "text-emerald-200/80" : "text-ink-500";
  const hintColor = accent === "forest" ? "text-emerald-200" : "text-ink-500";

  return (
    <div className={`rounded-2xl border p-5 shadow-card ${styles}`}>
      <div className={`text-xs font-medium ${labelColor}`}>{label}</div>
      <div className="mt-2 text-2xl font-bold tracking-tight">{value}</div>
      {hint && <div className={`mt-1 text-[11px] ${hintColor}`}>{hint}</div>}
    </div>
  );
}

export function ErrorAlert({ message }: { message: string }) {
  return (
    <div className="flex items-start gap-2.5 rounded-xl border border-rose-200 bg-rose-50 p-3.5 text-xs text-rose-800">
      <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-600" />
      <span>{message}</span>
    </div>
  );
}

export function SuccessAlert({ message }: { message: string }) {
  return (
    <div className="flex items-start gap-2.5 rounded-xl border border-emerald-200 bg-forest-100 p-3.5 text-xs text-forest-900">
      <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-forest-700" />
      <span>{message}</span>
    </div>
  );
}

export function EmptyState({
  title,
  description,
  action,
}: {
  title: string;
  description: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="rounded-2xl border border-dashed border-[#C7D8CE] bg-white p-8 text-center">
      <Info className="mx-auto mb-2.5 h-8 w-8 text-forest-600" />
      <h3 className="text-sm font-semibold text-ink-900">{title}</h3>
      <p className="mx-auto mt-1 max-w-md text-xs text-ink-500">{description}</p>
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export interface ProgressStep {
  key: string;
  label: string;
  to: string;
  status: "done" | "current" | "pending";
}

export function CaseProgressTracker({
  caseId,
  activeStep,
  evidenceCount = 0,
  processedCount = 0,
  intelDone = false,
  claimsCount = 0,
  reportsCount = 0,
}: {
  caseId: string;
  activeStep: "overview" | "evidence" | "processing" | "intelligence" | "apci" | "assistant" | "reports";
  evidenceCount?: number;
  processedCount?: number;
  intelDone?: boolean;
  claimsCount?: number;
  reportsCount?: number;
}) {
  const steps = [
    { key: "overview", label: "1. Case Overview", to: `/police/cases/${caseId}`, done: true },
    { key: "evidence", label: "2. Add Evidence", to: `/police/cases/${caseId}`, done: evidenceCount > 0 },
    { key: "processing", label: "3. Process Data", to: `/police/cases/${caseId}`, done: processedCount > 0 },
    { key: "intelligence", label: "4. Analyse", to: `/police/cases/${caseId}/intelligence`, done: intelDone },
    { key: "apci", label: "5. Verify (APCI)", to: `/police/cases/${caseId}/apci`, done: claimsCount > 0 },
    { key: "assistant", label: "6. AI Assistant", to: `/police/cases/${caseId}/assistant`, done: false },
    { key: "reports", label: "7. Reports", to: `/police/cases/${caseId}/reports`, done: reportsCount > 0 },
  ];

  return (
    <div className="rounded-2xl border border-[#DCE6E0] bg-white p-4 shadow-card">
      <div className="mb-2.5 text-[11px] font-semibold uppercase tracking-wider text-ink-500">
        Guided Investigation Journey
      </div>
      <div className="grid gap-2 sm:grid-cols-4 lg:grid-cols-7">
        {steps.map((s) => {
          const isActive = s.key === activeStep;
          return (
            <Link
              key={s.key}
              to={s.to}
              className={`flex items-center justify-between rounded-xl border px-3 py-2 text-xs font-medium transition ${
                isActive
                  ? "border-forest-700 bg-forest-900 text-white shadow-sm"
                  : s.done
                    ? "border-emerald-200 bg-forest-100 text-forest-700 hover:border-forest-500"
                    : "border-[#DCE6E0] bg-forest-50 text-ink-700 hover:border-forest-500/50"
              }`}
            >
              <span className="truncate">{s.label}</span>
              {s.done && !isActive && <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-forest-700" />}
            </Link>
          );
        })}
      </div>
    </div>
  );
}
