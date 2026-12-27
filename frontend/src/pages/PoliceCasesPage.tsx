import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ClipboardList, FolderOpen, Search } from "lucide-react";
import {
  apiRequest,
  CASE_STATUS_OPTIONS,
  CaseDashboardData,
  CaseListResponse,
  COMPLAINT_CATEGORIES,
} from "../api/client";
import { EmptyState, PageHeader, StatCard } from "../components/UiPrimitives";
import { PortalLayout } from "../layouts/PortalLayout";

export function PoliceCasesPage() {
  const [dashboard, setDashboard] = useState<CaseDashboardData | null>(null);
  const [cases, setCases] = useState<CaseListResponse | null>(null);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [category, setCategory] = useState("");
  const [sortOrder, setSortOrder] = useState<"desc" | "asc">("desc");
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);

  const loadCases = useCallback(async () => {
    setLoading(true);
    const params = new URLSearchParams({
      page: String(page),
      page_size: "10",
      sort_order: sortOrder,
    });
    if (search.trim()) params.set("search", search.trim());
    if (statusFilter) params.set("status", statusFilter);
    if (category) params.set("category", category);

    try {
      const [dash, list] = await Promise.all([
        apiRequest<CaseDashboardData>("/police/cases/dashboard"),
        apiRequest<CaseListResponse>(`/police/cases?${params}`),
      ]);
      setDashboard(dash);
      setCases(list);
    } finally {
      setLoading(false);
    }
  }, [page, sortOrder, search, statusFilter, category]);

  useEffect(() => {
    void loadCases();
  }, [loadCases]);

  const totalPages = cases ? Math.max(1, Math.ceil(cases.total / cases.page_size)) : 1;

  return (
    <PortalLayout
      portalTitle="Investigation Workbench"
      portalSubtitle="Assigned Investigation Cases"
    >
      <div className="space-y-6">
        <PageHeader
          title="My Investigation Cases"
          description="Open an assigned case to manage digital evidence, run intelligence analysis, verify APCI claims, and generate reports."
          actions={
            <Link
              to="/police/queue"
              className="inline-flex items-center gap-2 rounded-xl border border-[#DCE6E0] bg-white px-4 py-2 text-xs font-semibold text-ink-900 hover:bg-forest-50"
            >
              <ClipboardList className="h-4 w-4 text-forest-700" />
              Complaint Queue
            </Link>
          }
        />

        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
          <StatCard
            label="Total Assigned"
            value={dashboard?.total_assigned ?? 0}
            accent="forest"
          />
          <StatCard label="Newly Assigned (OPEN)" value={dashboard?.newly_assigned ?? 0} />
          <StatCard label="Under Investigation" value={dashboard?.under_investigation ?? 0} />
          <StatCard label="Awaiting Evidence" value={dashboard?.awaiting_evidence ?? 0} />
          <StatCard
            label="Requiring Attention"
            value={dashboard?.requiring_attention ?? 0}
            accent={(dashboard?.requiring_attention ?? 0) > 0 ? "amber" : "default"}
          />
        </div>

        <div className="grid gap-3 rounded-2xl border border-[#DCE6E0] bg-white p-4 shadow-card sm:grid-cols-4">
          <div className="relative">
            <Search className="absolute left-3 top-2.5 h-4 w-4 text-ink-500" />
            <input
              type="text"
              value={search}
              onChange={(e) => {
                setPage(1);
                setSearch(e.target.value);
              }}
              placeholder="Search case no. or title..."
              className="w-full rounded-xl border border-[#DCE6E0] bg-forest-50 py-2 pl-9 pr-3 text-xs text-ink-900 outline-none focus:border-forest-700"
            />
          </div>
          <select
            value={statusFilter}
            onChange={(e) => {
              setPage(1);
              setStatusFilter(e.target.value);
            }}
            className="rounded-xl border border-[#DCE6E0] bg-forest-50 px-3 py-2 text-xs text-ink-900 outline-none focus:border-forest-700"
          >
            <option value="">All Case Statuses</option>
            {CASE_STATUS_OPTIONS.map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </select>
          <select
            value={category}
            onChange={(e) => {
              setPage(1);
              setCategory(e.target.value);
            }}
            className="rounded-xl border border-[#DCE6E0] bg-forest-50 px-3 py-2 text-xs text-ink-900 outline-none focus:border-forest-700"
          >
            <option value="">All Categories</option>
            {COMPLAINT_CATEGORIES.map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>
          <button
            type="button"
            onClick={() => setSortOrder((prev) => (prev === "desc" ? "asc" : "desc"))}
            className="rounded-xl border border-[#DCE6E0] bg-white px-3 py-2 text-xs font-medium text-ink-700 hover:bg-forest-50"
          >
            Sort: {sortOrder === "desc" ? "Recently Updated" : "Oldest First"}
          </button>
        </div>

        <div className="rounded-2xl border border-[#DCE6E0] bg-white p-6 shadow-card">
          <h2 className="mb-4 text-sm font-bold text-ink-900">Authorised Assigned Cases</h2>
          {loading ? (
            <div className="py-10 text-center text-xs text-ink-500">Loading cases...</div>
          ) : !cases || cases.items.length === 0 ? (
            <EmptyState
              title="No assigned cases found"
              description="Review a submitted complaint in the Complaint Review Queue and click CREATE INVESTIGATION CASE to start."
              action={
                <Link
                  to="/police/queue"
                  className="inline-flex items-center gap-1.5 rounded-xl bg-forest-700 px-4 py-2 text-xs font-semibold text-white hover:bg-forest-900"
                >
                  Open Complaint Queue
                </Link>
              }
            />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-[#DCE6E0] text-ink-500">
                  <tr>
                    <th className="pb-3 font-semibold">Case No.</th>
                    <th className="pb-3 font-semibold">Complaint Ref</th>
                    <th className="pb-3 font-semibold">Title</th>
                    <th className="pb-3 font-semibold">Assigned IO</th>
                    <th className="pb-3 font-semibold">Status</th>
                    <th className="pb-3 font-semibold">Updated</th>
                    <th className="pb-3 text-right font-semibold">Workspace</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#EAF0EC]">
                  {cases.items.map((c) => (
                    <tr key={c.id} className="hover:bg-forest-50/60">
                      <td className="py-3.5 font-mono font-semibold text-forest-700">
                        {c.case_number}
                      </td>
                      <td className="py-3.5 font-mono text-ink-700">{c.origin_complaint_ref}</td>
                      <td className="py-3.5 font-medium text-ink-900">{c.title}</td>
                      <td className="py-3.5 text-ink-700">{c.assigned_io_names.join(", ")}</td>
                      <td className="py-3.5">
                        <span className="rounded-full border border-emerald-200 bg-forest-100 px-2.5 py-0.5 text-[11px] font-semibold text-forest-700">
                          {c.status}
                        </span>
                      </td>
                      <td className="py-3.5 text-ink-500">
                        {new Date(c.updated_at).toLocaleString()}
                      </td>
                      <td className="py-3.5 text-right">
                        <Link
                          to={`/police/cases/${c.id}`}
                          className="inline-flex items-center gap-1.5 rounded-lg bg-forest-700 px-3 py-1.5 text-[11px] font-semibold text-white hover:bg-forest-900"
                        >
                          <FolderOpen className="h-3.5 w-3.5" />
                          Open Case
                        </Link>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {totalPages > 1 && (
            <div className="mt-4 flex items-center justify-end gap-2 border-t border-[#EAF0EC] pt-4 text-xs">
              <button
                type="button"
                disabled={page <= 1}
                onClick={() => setPage((p) => p - 1)}
                className="rounded-lg border border-[#DCE6E0] bg-white px-3 py-1.5 font-medium text-ink-700 hover:bg-forest-50 disabled:opacity-40"
              >
                Previous
              </button>
              <span className="text-ink-500">
                Page {page} of {totalPages}
              </span>
              <button
                type="button"
                disabled={page >= totalPages}
                onClick={() => setPage((p) => p + 1)}
                className="rounded-lg border border-[#DCE6E0] bg-white px-3 py-1.5 font-medium text-ink-700 hover:bg-forest-50 disabled:opacity-40"
              >
                Next
              </button>
            </div>
          )}
        </div>
      </div>
    </PortalLayout>
  );
}
