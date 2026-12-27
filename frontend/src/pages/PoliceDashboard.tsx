import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, Briefcase, ClipboardList, ShieldCheck } from "lucide-react";
import { apiRequest } from "../api/client";
import { useAuth } from "../auth/AuthContext";
import { PageHeader, StatCard } from "../components/UiPrimitives";
import { PortalLayout } from "../layouts/PortalLayout";

interface PoliceDashboardPayload {
  officer_id: string;
  full_name: string;
  role: string;
  assigned_cases_count: number;
  pending_queue_count: number;
  pending_queue_access: boolean;
}

export function PoliceDashboard() {
  const { user } = useAuth();
  const [data, setData] = useState<PoliceDashboardPayload | null>(null);

  useEffect(() => {
    apiRequest<PoliceDashboardPayload>("/police/dashboard").then(setData).catch(() => {});
  }, []);

  return (
    <PortalLayout
      portalTitle="Investigation Workbench"
      portalSubtitle="Investigating Officer Workspace"
    >
      <div className="space-y-6">
        <PageHeader
          title={`Welcome, ${data?.full_name ?? user?.full_name ?? "Officer"}`}
          description="Review incoming public cybercrime complaints or open your assigned investigation cases."
          actions={
            <>
              <Link
                to="/police/cases"
                className="inline-flex items-center gap-2 rounded-xl bg-forest-700 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-forest-900"
              >
                <Briefcase className="h-4 w-4" />
                Open My Cases
                <ArrowRight className="h-4 w-4" />
              </Link>
              <Link
                to="/police/queue"
                className="inline-flex items-center gap-2 rounded-xl border border-[#DCE6E0] bg-white px-4 py-2.5 text-sm font-semibold text-ink-900 transition hover:bg-forest-50"
              >
                <ClipboardList className="h-4 w-4 text-forest-700" />
                Complaint Review Queue
              </Link>
            </>
          }
        />

        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <StatCard
            label="Assigned Cases"
            value={data?.assigned_cases_count ?? 0}
            hint="Cases you are authorised to investigate"
            accent="forest"
          />
          <StatCard
            label="Pending Review Queue"
            value={data?.pending_queue_count ?? 0}
            hint="Complaints awaiting officer review"
            accent={(data?.pending_queue_count ?? 0) > 0 ? "amber" : "default"}
          />
          <StatCard
            label="Officer"
            value={data?.full_name ?? user?.full_name ?? "—"}
            hint="Authenticated officer profile"
          />
          <StatCard
            label="Access Role"
            value={data?.role ?? user?.role ?? "IO"}
            hint="Case-scoped access enforced"
          />
        </div>

        <div className="grid gap-5 md:grid-cols-2">
          <div className="flex flex-col justify-between rounded-2xl border border-[#DCE6E0] bg-white p-6 shadow-card">
            <div>
              <div className="inline-flex rounded-xl bg-forest-100 p-2.5 text-forest-700">
                <ClipboardList className="h-5 w-5" />
              </div>
              <h2 className="mt-4 text-base font-bold text-ink-900">
                1. Review Submitted Complaints
              </h2>
              <p className="mt-1.5 text-sm leading-relaxed text-ink-500">
                Inspect public cybercrime reports, request missing transaction or contact details
                from complainants, and explicitly create an investigation case when ready.
              </p>
            </div>
            <div className="mt-5">
              <Link
                to="/police/queue"
                className="inline-flex items-center gap-1.5 text-sm font-semibold text-forest-700 hover:text-forest-900"
              >
                Go to Complaint Review Queue
                <ArrowRight className="h-4 w-4" />
              </Link>
            </div>
          </div>

          <div className="flex flex-col justify-between rounded-2xl border border-[#DCE6E0] bg-white p-6 shadow-card">
            <div>
              <div className="inline-flex rounded-xl bg-forest-100 p-2.5 text-forest-700">
                <ShieldCheck className="h-5 w-5" />
              </div>
              <h2 className="mt-4 text-base font-bold text-ink-900">
                2. Investigate &amp; Verify Findings (APCI)
              </h2>
              <p className="mt-1.5 text-sm leading-relaxed text-ink-500">
                Open an assigned case to upload digital evidence, auto-parse telecom and bank
                records, explore the Evidence Graph, verify Proof-Carrying Claims, and export PDF
                reports.
              </p>
            </div>
            <div className="mt-5">
              <Link
                to="/police/cases"
                className="inline-flex items-center gap-1.5 text-sm font-semibold text-forest-700 hover:text-forest-900"
              >
                View Assigned Cases
                <ArrowRight className="h-4 w-4" />
              </Link>
            </div>
          </div>
        </div>
      </div>
    </PortalLayout>
  );
}
