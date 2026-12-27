import React, { useCallback, useEffect, useState } from "react";
import {
  AdminCaseItem,
  ApiError,
  apiRequest,
  AuditLogEntry,
  HealthResponse,
  UserPublic,
  UserRole,
} from "../api/client";
import { useAuth } from "../auth/AuthContext";
import { ErrorAlert, PageHeader, StatCard } from "../components/UiPrimitives";
import { PortalLayout } from "../layouts/PortalLayout";

export function AdminDashboard() {
  const { user } = useAuth();
  const [users, setUsers] = useState<UserPublic[]>([]);
  const [cases, setCases] = useState<AdminCaseItem[]>([]);
  const [auditLogs, setAuditLogs] = useState<AuditLogEntry[]>([]);
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  const [newName, setNewName] = useState("");
  const [newEmail, setNewEmail] = useState("");
  const [newRole, setNewRole] = useState<UserRole>("IO");
  const [newPassword, setNewPassword] = useState("");
  const [creating, setCreating] = useState(false);

  const [assignCaseId, setAssignCaseId] = useState("");
  const [assignIoId, setAssignIoId] = useState("");
  const [assignReason, setAssignReason] = useState("");

  const loadData = useCallback(async () => {
    try {
      const [u, c, a, h] = await Promise.all([
        apiRequest<UserPublic[]>("/admin/users"),
        apiRequest<AdminCaseItem[]>("/admin/cases"),
        apiRequest<AuditLogEntry[]>("/admin/audit-logs?limit=25"),
        apiRequest<HealthResponse>("/admin/system-health"),
      ]);
      setUsers(u);
      setCases(c);
      setAuditLogs(a);
      setHealth(h);
      setError(null);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load administrative data.");
    }
  }, []);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const handleCreateUser = async (e: React.FormEvent) => {
    e.preventDefault();
    setCreating(true);
    setError(null);
    try {
      await apiRequest<UserPublic>("/admin/users", {
        method: "POST",
        body: JSON.stringify({
          full_name: newName,
          email: newEmail,
          role: newRole,
          password: newPassword,
        }),
      });
      setNewName("");
      setNewEmail("");
      setNewPassword("");
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to create account.");
    } finally {
      setCreating(false);
    }
  };

  const handleToggleActive = async (target: UserPublic) => {
    try {
      await apiRequest<UserPublic>(`/admin/users/${target.id}/status`, {
        method: "PATCH",
        body: JSON.stringify({ is_active: !target.is_active }),
      });
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to update account status.");
    }
  };

  const handleAssignIo = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!assignCaseId || !assignIoId || !assignReason.trim()) return;
    try {
      await apiRequest(`/admin/cases/${assignCaseId}/assignments`, {
        method: "POST",
        body: JSON.stringify({ io_user_id: assignIoId, reason: assignReason }),
      });
      setAssignReason("");
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to assign officer.");
    }
  };

  const handleUnassignIo = async (caseId: string, ioUserId: string) => {
    try {
      await apiRequest(`/admin/cases/${caseId}/assignments/${ioUserId}/unassign`, {
        method: "POST",
        body: JSON.stringify({ reason: "Reassigned / unassigned by administrator." }),
      });
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to unassign officer.");
    }
  };

  const ioUsers = users.filter((u) => u.role === "IO" && u.is_active);

  return (
    <PortalLayout
      portalTitle="Admin Console"
      portalSubtitle="Account Provisioning, Case Assignments & Audit Trail"
    >
      <div className="space-y-6">
        <PageHeader
          title="System Administration"
          description="Provision Investigating Officer accounts, manage case assignments, and monitor the hash-chained audit trail."
        />

        <div className="grid gap-4 sm:grid-cols-3">
          <StatCard
            label="Administrator"
            value={user?.full_name ?? "Admin"}
            hint={`${user?.role ?? "ADMIN"} (No routine evidence access)`}
            accent="forest"
          />
          <StatCard
            label="API & PostgreSQL Health"
            value={
              health
                ? `${health.api_status.toUpperCase()} • ${health.database_status}`
                : "Checking..."
            }
            hint={`Version ${health?.version ?? "—"}`}
          />
          <StatCard
            label="Provisioned Accounts"
            value={users.length}
            hint={`Audit entries loaded: ${auditLogs.length}+`}
          />
        </div>

        {error && <ErrorAlert message={error} />}

        <div className="rounded-2xl border border-[#DCE6E0] bg-white p-6 shadow-card">
          <h2 className="mb-4 text-sm font-bold text-ink-900">Provision Account</h2>
          <form onSubmit={handleCreateUser} className="grid gap-3 sm:grid-cols-5">
            <input
              type="text"
              required
              placeholder="Full Name"
              value={newName}
              onChange={(e) => setNewName(e.target.value)}
              className="rounded-xl border border-[#DCE6E0] bg-forest-50 px-3 py-2 text-xs text-ink-900 outline-none focus:border-forest-700"
            />
            <input
              type="email"
              required
              placeholder="Email"
              value={newEmail}
              onChange={(e) => setNewEmail(e.target.value)}
              className="rounded-xl border border-[#DCE6E0] bg-forest-50 px-3 py-2 text-xs text-ink-900 outline-none focus:border-forest-700"
            />
            <select
              value={newRole}
              onChange={(e) => setNewRole(e.target.value as UserRole)}
              className="rounded-xl border border-[#DCE6E0] bg-forest-50 px-3 py-2 text-xs text-ink-900 outline-none focus:border-forest-700"
            >
              <option value="IO">IO</option>
              <option value="ADMIN">ADMIN</option>
            </select>
            <input
              type="password"
              required
              placeholder="Password (min 10 chars)"
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              className="rounded-xl border border-[#DCE6E0] bg-forest-50 px-3 py-2 text-xs text-ink-900 outline-none focus:border-forest-700"
            />
            <button
              type="submit"
              disabled={creating}
              className="rounded-xl bg-forest-700 px-3 py-2 text-xs font-semibold text-white transition hover:bg-forest-900 disabled:opacity-50"
            >
              {creating ? "Creating..." : "Create Account"}
            </button>
          </form>
        </div>

        <div className="rounded-2xl border border-[#DCE6E0] bg-white p-6 shadow-card">
          <h2 className="mb-4 text-sm font-bold text-ink-900">User Accounts</h2>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-[#DCE6E0] text-ink-500">
                <tr>
                  <th className="pb-2.5 font-semibold">Name</th>
                  <th className="pb-2.5 font-semibold">Email</th>
                  <th className="pb-2.5 font-semibold">Role</th>
                  <th className="pb-2.5 font-semibold">Status</th>
                  <th className="pb-2.5 text-right font-semibold">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#EAF0EC]">
                {users.map((u) => (
                  <tr key={u.id} className="hover:bg-forest-50/50">
                    <td className="py-3 font-semibold text-ink-900">{u.full_name}</td>
                    <td className="py-3 text-ink-700">{u.email}</td>
                    <td className="py-3 font-semibold text-forest-700">{u.role}</td>
                    <td className="py-3">
                      <span
                        className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                          u.is_active
                            ? "bg-forest-100 text-forest-700"
                            : "bg-rose-100 text-rose-800"
                        }`}
                      >
                        {u.is_active ? "Active" : "Disabled"}
                      </span>
                    </td>
                    <td className="py-3 text-right">
                      {u.id !== user?.id && (
                        <button
                          type="button"
                          onClick={() => handleToggleActive(u)}
                          className="rounded-lg border border-[#DCE6E0] bg-white px-3 py-1 text-[11px] font-semibold text-ink-700 hover:bg-forest-50"
                        >
                          {u.is_active ? "Disable" : "Enable"}
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div className="rounded-2xl border border-[#DCE6E0] bg-white p-6 shadow-card">
          <h2 className="mb-4 text-sm font-bold text-ink-900">
            Case Assignment Administration (Metadata Only)
          </h2>
          <form onSubmit={handleAssignIo} className="mb-4 grid gap-3 sm:grid-cols-4">
            <select
              required
              value={assignCaseId}
              onChange={(e) => setAssignCaseId(e.target.value)}
              className="rounded-xl border border-[#DCE6E0] bg-forest-50 px-3 py-2 text-xs text-ink-900 outline-none focus:border-forest-700"
            >
              <option value="">Select Case...</option>
              {cases.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.case_number} — {c.title}
                </option>
              ))}
            </select>
            <select
              required
              value={assignIoId}
              onChange={(e) => setAssignIoId(e.target.value)}
              className="rounded-xl border border-[#DCE6E0] bg-forest-50 px-3 py-2 text-xs text-ink-900 outline-none focus:border-forest-700"
            >
              <option value="">Select IO...</option>
              {ioUsers.map((io) => (
                <option key={io.id} value={io.id}>
                  {io.full_name} ({io.email})
                </option>
              ))}
            </select>
            <input
              type="text"
              required
              minLength={3}
              value={assignReason}
              onChange={(e) => setAssignReason(e.target.value)}
              placeholder="Assignment reason..."
              className="rounded-xl border border-[#DCE6E0] bg-forest-50 px-3 py-2 text-xs text-ink-900 outline-none focus:border-forest-700"
            />
            <button
              type="submit"
              className="rounded-xl bg-forest-700 px-3 py-2 text-xs font-semibold text-white hover:bg-forest-900"
            >
              Assign Officer
            </button>
          </form>

          <div className="space-y-2 text-xs">
            {cases.map((c) => (
              <div
                key={c.id}
                className="rounded-xl border border-[#DCE6E0] bg-forest-50/70 p-3.5"
              >
                <div className="font-mono font-bold text-forest-700">
                  {c.case_number} • {c.status}
                </div>
                <div className="mt-1.5 flex flex-wrap gap-2">
                  {c.assignments.map((a) => (
                    <span
                      key={a.id}
                      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-medium ${
                        a.is_active
                          ? "border-emerald-200 bg-white text-forest-900"
                          : "border-[#DCE6E0] bg-slate-100 text-ink-500 line-through"
                      }`}
                    >
                      {a.io_full_name}
                      {a.is_active && (
                        <button
                          type="button"
                          onClick={() => handleUnassignIo(c.id, a.io_user_id)}
                          className="font-bold text-rose-600 hover:text-rose-800"
                        >
                          ×
                        </button>
                      )}
                    </span>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="rounded-2xl border border-[#DCE6E0] bg-white p-6 shadow-card">
          <h2 className="mb-4 text-sm font-bold text-ink-900">
            Hash-Chained Audit Trail (Read-Only)
          </h2>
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
