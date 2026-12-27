import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { PlusCircle, FileSearch } from "lucide-react";
import {
  apiRequest,
  ComplainantDashboardData,
  ComplaintSummary,
} from "../api/client";
import { useAuth } from "../auth/AuthContext";
import { StatusBadge } from "../components/StatusBadge";
import { EmptyState, ErrorAlert, PageHeader, StatCard } from "../components/UiPrimitives";
import { PortalLayout } from "../layouts/PortalLayout";

export function ComplainantDashboard() {
  const { user } = useAuth();
  const [dashboard, setDashboard] = useState<ComplainantDashboardData | null>(null);
  const [complaints, setComplaints] = useState<ComplaintSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([
      apiRequest<ComplainantDashboardData>("/complainant/dashboard"),
      apiRequest<ComplaintSummary[]>("/complainant/complaints"),
    ])
      .then(([dash, list]) => {
        setDashboard(dash);
        setComplaints(list);
      })
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  }, []);

  return (
    <PortalLayout
      portalTitle="Complainant Portal"
      portalSubtitle="Submit complaints and track approved status updates"
    >
      <div className="space-y-6">
        <PageHeader
          title={`Welcome, ${user?.full_name ?? "Complainant"}`}
          description="File a new cybercrime complaint using our guided 6-step form, or track updates on your existing submissions."
          actions={
            <Link
              to="/complainant/new"
              className="inline-flex items-center gap-2 rounded-xl bg-forest-700 px-5 py-2.5 text-sm font-semibold text-white transition hover:bg-forest-600"
            >
              <PlusCircle className="h-4 w-4" />
              Submit New Complaint
            </Link>
          }
        />

        {error && <ErrorAlert message={error} />}

        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <StatCard
            label="Total Submitted"
            value={dashboard?.total_submitted ?? 0}
            accent="forest"
            hint="Your filed complaints"
          />
          <StatCard
            label="Awaiting Review"
            value={dashboard?.awaiting_review ?? 0}
            hint="Pending police verification"
          />
          <StatCard
            label="Action Required"
            value={dashboard?.info_required ?? 0}
            accent={dashboard && dashboard.info_required > 0 ? "amber" : "default"}
            hint="Additional info requested"
          />
          <StatCard
            label="Under Review"
            value={dashboard?.under_review ?? 0}
            hint="Currently being verified"
          />
        </div>

        <div className="rounded-2xl border border-[#DCE6E0] bg-white p-6 shadow-card">
          <div className="mb-4 flex items-center justify-between">
            <div>
              <h2 className="text-base font-bold text-ink-900">My Complaints</h2>
              <p className="text-xs text-ink-500">
                Select any complaint to view its approved timeline or respond to officer requests.
              </p>
            </div>
            <span className="rounded-full bg-forest-50 px-3 py-1 text-xs font-medium text-ink-700">
              {complaints.length} record(s)
            </span>
          </div>

          {loading ? (
            <div className="py-10 text-center text-xs text-ink-500">Loading your complaints...</div>
          ) : complaints.length === 0 ? (
            <EmptyState
              title="No complaints submitted yet"
              description="Click 'Submit New Complaint' to report a cybercrime incident and receive a tracking reference number."
              action={
                <Link
                  to="/complainant/new"
                  className="inline-flex items-center gap-2 rounded-xl bg-forest-700 px-4 py-2 text-xs font-semibold text-white hover:bg-forest-600"
                >
                  <PlusCircle className="h-3.5 w-3.5" />
                  File Your First Complaint
                </Link>
              }
            />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-[#E6EFEA] text-ink-500">
                  <tr>
                    <th className="pb-3 font-semibold">Reference No.</th>
                    <th className="pb-3 font-semibold">Category</th>
                    <th className="pb-3 font-semibold">Submitted</th>
                    <th className="pb-3 font-semibold">Status</th>
                    <th className="pb-3 font-semibold">Last Updated</th>
                    <th className="pb-3 text-right font-semibold">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#EFF5F1]">
                  {complaints.map((c) => (
                    <tr key={c.id} className="hover:bg-forest-50/60">
                      <td className="py-3.5 font-mono font-semibold text-forest-700">
                        {c.reference_number}
                      </td>
                      <td className="py-3.5 font-medium text-ink-900">{c.category}</td>
                      <td className="py-3.5 text-ink-500">
                        {new Date(c.created_at).toLocaleDateString()}
                      </td>
                      <td className="py-3.5">
                        <StatusBadge status={c.status} />
                      </td>
                      <td className="py-3.5 text-ink-500">
                        {new Date(c.updated_at).toLocaleString()}
                      </td>
                      <td className="py-3.5 text-right">
                        <Link
                          to={`/complainant/complaints/${c.id}`}
                          className="inline-flex items-center gap-1 rounded-lg border border-[#DCE6E0] bg-white px-3 py-1.5 text-[11px] font-semibold text-ink-900 transition hover:border-forest-500 hover:text-forest-700"
                        >
                          <FileSearch className="h-3.5 w-3.5" />
                          Track Progress
                        </Link>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>
    </PortalLayout>
  );
}
