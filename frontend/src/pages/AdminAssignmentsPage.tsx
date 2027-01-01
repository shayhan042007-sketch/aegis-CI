import React, { useCallback, useEffect, useState } from "react";
import { AdminCaseItem, ApiError, apiRequest, UserPublic } from "../api/client";
import { ErrorAlert, PageHeader, StatCard } from "../components/UiPrimitives";
import { PortalLayout } from "../layouts/PortalLayout";

export function AdminAssignmentsPage() {
  const [users, setUsers] = useState<UserPublic[]>([]);
  const [cases, setCases] = useState<AdminCaseItem[]>([]);
  const [error, setError] = useState<string | null>(null);

  const [assignCaseId, setAssignCaseId] = useState("");
  const [assignIoId, setAssignIoId] = useState("");
  const [assignReason, setAssignReason] = useState("");
  const [managedCaseId, setManagedCaseId] = useState<string | null>(null);
  const [taskRows, setTaskRows] = useState<{id:string;title:string;description:string;assigned_to_user_id:string;status:string;priority:string;due_at:string|null}[]>([]);
  const [taskTitle, setTaskTitle] = useState("");
  const [taskDescription, setTaskDescription] = useState("");
  const [taskPriority, setTaskPriority] = useState("MEDIUM");
  const [taskDue, setTaskDue] = useState("");
  const [taskAssignee, setTaskAssignee] = useState("");

  const loadData = useCallback(async () => {
    try {
      const [u, c] = await Promise.all([
        apiRequest<UserPublic[]>("/admin/users"),
        apiRequest<AdminCaseItem[]>("/admin/cases"),
      ]);
      setUsers(u);
      setCases(c);
      setError(null);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load case assignments.");
    }
  }, []);

  useEffect(() => {
    void loadData();
  }, [loadData]);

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

  const openTasks = async (caseId: string) => {
    try { const rows = await apiRequest<typeof taskRows>(`/admin/cases/${caseId}/tasks`); setTaskRows(rows); setManagedCaseId(caseId); setTaskAssignee(cases.find((c)=>c.id===caseId)?.assignments.find((a)=>a.is_active)?.io_user_id ?? ""); }
    catch (err) { setError(err instanceof ApiError ? err.message : "Could not load case tasks."); }
  };

  const createManagedTask = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!managedCaseId || !taskTitle.trim() || !taskAssignee) return;
    try { await apiRequest(`/admin/cases/${managedCaseId}/tasks`, {method:"POST",body:JSON.stringify({assigned_to_user_id:taskAssignee,title:taskTitle,description:taskDescription,priority:taskPriority,due_at:taskDue?new Date(taskDue).toISOString():null})}); setTaskTitle(""); setTaskDescription(""); setTaskDue(""); await openTasks(managedCaseId); }
    catch (err) { setError(err instanceof ApiError ? err.message : "Could not assign task."); }
  };

  const ioUsers = users.filter((u) => u.role === "IO" && u.is_active);
  const activeAssignments = cases.reduce(
    (sum, c) => sum + c.assignments.filter((a) => a.is_active).length,
    0,
  );

  return (
    <PortalLayout
      portalTitle="Case Assignments"
      portalSubtitle="Case Assignment Administration (Metadata Only)"
    >
      <div className="space-y-6">
        <PageHeader
          title="Case Assignment Administration (Metadata Only)"
          description="Assign or unassign active Investigating Officers without routine access to case evidence."
        />

        <div className="grid gap-4 sm:grid-cols-3">
          <StatCard label="Total Cases" value={cases.length} accent="forest" />
          <StatCard label="Active IO Assignments" value={activeAssignments} />
          <StatCard label="Active Investigating Officers" value={ioUsers.length} />
        </div>

        {error && <ErrorAlert message={error} />}

        <div className="rounded-2xl border border-[#DCE6E0] bg-white p-6 shadow-card">
          <h2 className="mb-4 text-sm font-bold text-ink-900">Assign Officer to Case</h2>
          <form onSubmit={handleAssignIo} className="mb-6 grid gap-3 sm:grid-cols-4">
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
                <button type="button" onClick={()=>void openTasks(c.id)} className="mt-3 rounded-lg border border-[#DCE6E0] bg-white px-3 py-1.5 text-[11px] font-semibold">Manage investigation tasks</button>
                {managedCaseId===c.id && <div className="mt-3 rounded-xl border border-[#DCE6E0] bg-white p-3"><form onSubmit={(event)=>void createManagedTask(event)} className="grid gap-2 sm:grid-cols-2"><input value={taskTitle} onChange={(event)=>setTaskTitle(event.target.value)} required minLength={3} placeholder="Task title" className="rounded-lg border px-2 py-2"/><select value={taskAssignee} onChange={(event)=>setTaskAssignee(event.target.value)} className="rounded-lg border px-2"><option value="">Select assigned IO</option>{c.assignments.filter((a)=>a.is_active).map((a)=><option key={a.io_user_id} value={a.io_user_id}>{a.io_full_name}</option>)}</select><input value={taskDescription} onChange={(event)=>setTaskDescription(event.target.value)} placeholder="Description" className="rounded-lg border px-2 py-2"/><select value={taskPriority} onChange={(event)=>setTaskPriority(event.target.value)} className="rounded-lg border px-2 py-2"><option>LOW</option><option>MEDIUM</option><option>HIGH</option><option>CRITICAL</option></select><input type="datetime-local" value={taskDue} onChange={(event)=>setTaskDue(event.target.value)} aria-label="Task deadline" className="rounded-lg border px-2 py-2"/><div className="flex gap-2"><button className="rounded-lg bg-forest-700 px-3 py-2 font-semibold text-white">Assign task</button><button type="button" onClick={()=>setManagedCaseId(null)} className="rounded-lg border px-3 py-2">Close</button></div></form><ul className="mt-3 space-y-2">{taskRows.map((task)=><li key={task.id} className="flex flex-wrap items-center justify-between gap-2 border-t pt-2"><span><b>{task.title}</b><small className="ml-2 text-ink-500">{users.find((user)=>user.id===task.assigned_to_user_id)?.full_name ?? "IO"} · {task.priority}{task.due_at&&` · due ${new Date(task.due_at).toLocaleString()}`}</small></span><div className="flex gap-2"><select aria-label={`Reassign ${task.title}`} value={task.assigned_to_user_id} onChange={async (event)=>{try {await apiRequest(`/admin/tasks/${task.id}`,{method:"PATCH",body:JSON.stringify({assigned_to_user_id:event.target.value})}); await openTasks(c.id);}catch(err){setError(err instanceof ApiError?err.message:"Could not reassign task.");}}} className="rounded border px-2 py-1">{c.assignments.filter((a)=>a.is_active).map((a)=><option key={a.io_user_id} value={a.io_user_id}>{a.io_full_name}</option>)}</select><select aria-label={`Priority for ${task.title}`} value={task.priority} onChange={async (event)=>{try {await apiRequest(`/admin/tasks/${task.id}`,{method:"PATCH",body:JSON.stringify({priority:event.target.value})}); await openTasks(c.id);}catch(err){setError(err instanceof ApiError?err.message:"Could not update task priority.");}}} className="rounded border px-2 py-1"><option>LOW</option><option>MEDIUM</option><option>HIGH</option><option>CRITICAL</option></select><select aria-label={`Status for ${task.title}`} value={task.status} onChange={async (event)=>{try {await apiRequest(`/admin/tasks/${task.id}`,{method:"PATCH",body:JSON.stringify({status:event.target.value})}); await openTasks(c.id);}catch(err){setError(err instanceof ApiError?err.message:"Could not update task.");}}} className="rounded border px-2 py-1"><option>PENDING</option><option>IN_PROGRESS</option><option>COMPLETED</option><option>CANCELLED</option></select></div></li>)}</ul></div>}
              </div>
            ))}
          </div>
        </div>
      </div>
    </PortalLayout>
  );
}
