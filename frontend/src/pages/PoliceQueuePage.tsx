import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowLeft, Eye, Search } from "lucide-react";
import {
  apiRequest,
  COMPLAINT_CATEGORIES,
  ComplaintStatus,
  PoliceQueueResponse,
} from "../api/client";
import { StatusBadge } from "../components/StatusBadge";
import { EmptyState, PageHeader } from "../components/UiPrimitives";
import { PortalLayout } from "../layouts/PortalLayout";

const STATUS_OPTIONS: ComplaintStatus[] = [
  "SUBMITTED",
  "UNDER_REVIEW",
  "INFORMATION_REQUESTED",
  "INFORMATION_RECEIVED",
  "ACCEPTED_FOR_INVESTIGATION",
  "REJECTED_CLOSED",
];

export function PoliceQueuePage() {
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [district, setDistrict] = useState("");
  const [sortOrder, setSortOrder] = useState<"desc" | "asc">("desc");
  const [page, setPage] = useState(1);

  const [queue, setQueue] = useState<PoliceQueueResponse | null>(null);
  const [loading, setLoading] = useState(true);

  const fetchQueue = useCallback(async () => {
    setLoading(true);
    const params = new URLSearchParams({
      page: String(page),
      page_size: "10",
      sort_order: sortOrder,
    });
    if (search.trim()) params.set("search", search.trim());
    if (category) params.set("category", category);
    if (statusFilter) params.set("status", statusFilter);
    if (district.trim()) params.set("district", district.trim());

    try {
      const res = await apiRequest<PoliceQueueResponse>(`/police/complaint-queue?${params}`);
      setQueue(res);
    } finally {
      setLoading(false);
    }
  }, [page, sortOrder, search, category, statusFilter, district]);

  useEffect(() => {
    void fetchQueue();
  }, [fetchQueue]);

  const totalPages = queue ? Math.max(1, Math.ceil(queue.total / queue.page_size)) : 1;

  return (
    <PortalLayout
      portalTitle="Investigation Workbench"
      portalSubtitle="Complaint Review Queue"
    >
      <div className="space-y-6">
        <PageHeader
          title="Complaint Review Queue"
          description="Verify submitted cybercrime complaints, request missing details, or create an investigation case."
          actions={
            <Link
              to="/police"
              className="inline-flex items-center gap-1.5 rounded-xl border border-[#DCE6E0] bg-white px-3.5 py-2 text-xs font-semibold text-ink-900 hover:bg-forest-50"
            >
              <ArrowLeft className="h-3.5 w-3.5" />
              Back to Dashboard
            </Link>
          }
        />

        <div className="grid gap-3 rounded-2xl border border-[#DCE6E0] bg-white p-4 shadow-card sm:grid-cols-5">
          <div className="relative sm:col-span-2">
            <Search className="absolute left-3 top-2.5 h-4 w-4 text-ink-500" />
            <input
              type="text"
              value={search}
              onChange={(e) => {
                setPage(1);
                setSearch(e.target.value);
              }}
              placeholder="Search reference no. or complainant..."
              className="w-full rounded-xl border border-[#DCE6E0] bg-forest-50 py-2 pl-9 pr-3 text-xs text-ink-900 outline-none focus:border-forest-700"
            />
          </div>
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
          <select
            value={statusFilter}
            onChange={(e) => {
              setPage(1);
              setStatusFilter(e.target.value);
            }}
            className="rounded-xl border border-[#DCE6E0] bg-forest-50 px-3 py-2 text-xs text-ink-900 outline-none focus:border-forest-700"
          >
            <option value="">All Statuses</option>
            {STATUS_OPTIONS.map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </select>
          <div className="flex gap-2">
            <input
              type="text"
              value={district}
              onChange={(e) => {
                setPage(1);
                setDistrict(e.target.value);
              }}
              placeholder="District"
              className="w-full rounded-xl border border-[#DCE6E0] bg-forest-50 px-2.5 py-2 text-xs text-ink-900 outline-none focus:border-forest-700"
            />
            <button
              type="button"
              onClick={() => setSortOrder((prev) => (prev === "desc" ? "asc" : "desc"))}
              className="shrink-0 rounded-xl border border-[#DCE6E0] bg-white px-3 py-2 text-xs font-medium text-ink-700 hover:bg-forest-50"
            >
              {sortOrder === "desc" ? "Newest" : "Oldest"}
            </button>
          </div>
        </div>

        <div className="rounded-2xl border border-[#DCE6E0] bg-white p-6 shadow-card">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="text-sm font-bold text-ink-900">Submitted Complaints</h2>
            <span className="text-xs text-ink-500">
              Total matching: <strong className="text-ink-900">{queue?.total ?? 0}</strong>
            </span>
          </div>

          {loading ? (
            <div className="py-10 text-center text-xs text-ink-500">Loading review queue...</div>
          ) : !queue || queue.items.length === 0 ? (
            <EmptyState
              title="No matching complaints"
              description="Try clearing your search or status filters to view all submitted complaints."
            />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-[#DCE6E0] text-ink-500">
                  <tr>
                    <th className="pb-3 font-semibold">Reference</th>
                    <th className="pb-3 font-semibold">Complainant</th>
                    <th className="pb-3 font-semibold">Category</th>
                    <th className="pb-3 font-semibold">District</th>
                    <th className="pb-3 font-semibold">Amount Lost</th>
                    <th className="pb-3 font-semibold">Submitted</th>
                    <th className="pb-3 font-semibold">Status</th>
                    <th className="pb-3 text-right font-semibold">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#EAF0EC]">
                  {queue.items.map((item) => (
                    <tr key={item.id} className="hover:bg-forest-50/60">
                      <td className="py-3.5 font-mono font-semibold text-forest-700">
                        {item.reference_number}
                      </td>
                      <td className="py-3.5 font-medium text-ink-900">{item.complainant_name}</td>
                      <td className="py-3.5 text-ink-700">{item.category}</td>
                      <td className="py-3.5 text-ink-700">{item.district}</td>
                      <td className="py-3.5 text-ink-700">
                        {item.amount_lost ? `₹${item.amount_lost}` : "—"}
                      </td>
                      <td className="py-3.5 text-ink-500">
                        {new Date(item.created_at).toLocaleDateString()}
                      </td>
                      <td className="py-3.5">
                        <StatusBadge status={item.status} />
                      </td>
                      <td className="py-3.5 text-right">
                        <Link
                          to={`/police/complaints/${item.id}`}
                          className="inline-flex items-center gap-1.5 rounded-lg bg-forest-700 px-3 py-1.5 text-[11px] font-semibold text-white hover:bg-forest-900"
                        >
                          <Eye className="h-3.5 w-3.5" />
                          Review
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
