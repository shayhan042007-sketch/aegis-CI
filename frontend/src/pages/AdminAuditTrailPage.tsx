import { useCallback, useEffect, useState } from "react";
import { ApiError, apiRequest, AuditLogEntry } from "../api/client";
import { ErrorAlert, PageHeader, StatCard } from "../components/UiPrimitives";
import { PortalLayout } from "../layouts/PortalLayout";

export function AdminAuditTrailPage() {
  const [auditLogs, setAuditLogs] = useState<AuditLogEntry[]>([]);
  const [limit, setLimit] = useState(50);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    try {
      const a = await apiRequest<AuditLogEntry[]>(`/admin/audit-logs?limit=${limit}`);
      setAuditLogs(a);
      setError(null);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load audit trail.");
    }
  }, [limit]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  return (
    <PortalLayout
      portalTitle="Audit Trail"
      portalSubtitle="Hash-Chained Audit Trail (Read-Only)"
    >
      <div className="space-y-6">
        <PageHeader
          title="Hash-Chained Audit Trail (Read-Only)"
          description="Tamper-evident record of authentication, provisioning, assignment, and investigation events."
        />

        <div className="grid gap-4 sm:grid-cols-2">
          <StatCard label="Entries Loaded" value={auditLogs.length} accent="forest" />
          <StatCard
            label="Latest Entry"
            value={auditLogs[0] ? `#${auditLogs[0].id}` : "—"}
            hint={auditLogs[0]?.action ?? "No entries"}
          />
        </div>

        {error && <ErrorAlert message={error} />}

        <div className="rounded-2xl border border-[#DCE6E0] bg-white p-6 shadow-card">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
            <h2 className="text-sm font-bold text-ink-900">Audit Events</h2>
            <div className="flex items-center gap-2 text-xs">
              <label htmlFor="audit-limit" className="text-ink-500">
                Show latest
              </label>
              <select
                id="audit-limit"
                value={limit}
                onChange={(e) => setLimit(Number(e.target.value))}
                className="rounded-lg border border-[#DCE6E0] bg-forest-50 px-2.5 py-1.5 text-xs text-ink-900 outline-none focus:border-forest-700"
              >
                <option value={25}>25</option>
                <option value={50}>50</option>
                <option value={100}>100</option>
              </select>
              <button
                type="button"
                onClick={() => void loadData()}
                className="rounded-lg border border-[#DCE6E0] bg-white px-3 py-1.5 font-semibold text-ink-700 hover:bg-forest-50"
              >
                Refresh
              </button>
            </div>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-[#DCE6E0] text-ink-500">
                <tr>
                  <th className="pb-2.5 font-semibold">ID</th>
                  <th className="pb-2.5 font-semibold">Action</th>
                  <th className="pb-2.5 font-semibold">Object</th>
                  <th className="pb-2.5 font-semibold">Timestamp</th>
                  <th className="pb-2.5 font-semibold">Entry Hash</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#EAF0EC]">
                {auditLogs.map((log) => (
                  <tr key={log.id} className="hover:bg-forest-50/50">
                    <td className="py-2.5 text-ink-500">#{log.id}</td>
                    <td className="py-2.5 font-semibold text-forest-700">{log.action}</td>
                    <td className="py-2.5 text-ink-700">
                      {log.object_type}:{log.object_id.slice(0, 12)}
                    </td>
                    <td className="py-2.5 text-ink-500">
                      {new Date(log.timestamp).toLocaleString()}
                    </td>
                    <td className="py-2.5 font-mono text-[11px] text-ink-500">
                      {log.entry_hash.slice(0, 16)}...
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </PortalLayout>
  );
}
