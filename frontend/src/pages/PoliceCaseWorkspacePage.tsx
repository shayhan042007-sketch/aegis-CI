import React, { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import {
  ArrowLeft,
  FileText,
  MessageSquare,
  Shield,
  Sparkles,
  Upload,
} from "lucide-react";
import {
  ApiError,
  apiRequest,
  apiUpload,
  CASE_STATUS_OPTIONS,
  CaseDetailData,
  CaseStatus,
  EVIDENCE_TYPES_BY_CATEGORY,
  EvidenceCategory,
  EvidenceListItem,
  ReportDetailData,
} from "../api/client";
import { useAuth } from "../auth/AuthContext";
import {
  CaseProgressTracker,
  EmptyState,
  ErrorAlert,
  InfoTooltip,
  PageHeader,
  SuccessAlert,
} from "../components/UiPrimitives";
import { PortalLayout } from "../layouts/PortalLayout";

export function PoliceCaseWorkspacePage() {
  const { id } = useParams<{ id: string }>();
  const { user } = useAuth();
  const [caseData, setCaseData] = useState<CaseDetailData | null>(null);
  const [evidenceList, setEvidenceList] = useState<EvidenceListItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);

  // Status update
  const [newStatus, setNewStatus] = useState<CaseStatus>("UNDER_INVESTIGATION");
  const [statusReason, setStatusReason] = useState("");

  // Investigation note
  const [noteCategory, setNoteCategory] = useState("");
  const [noteText, setNoteText] = useState("");

  // Evidence intake form
  const [evTitle, setEvTitle] = useState("");
  const [evCategory, setEvCategory] = useState<EvidenceCategory>("TELECOM");
  const [evType, setEvType] = useState<string>(EVIDENCE_TYPES_BY_CATEGORY.TELECOM[0]);
  const [evDesc, setEvDesc] = useState("");
  const [evSourceOrg, setEvSourceOrg] = useState("");
  const [evSourceRef, setEvSourceRef] = useState("");
  const [evDateReceived, setEvDateReceived] = useState(() => {
    const now = new Date();
    now.setMinutes(now.getMinutes() - now.getTimezoneOffset());
    return now.toISOString().slice(0, 16);
  });
  const [evReceivingOfficer, setEvReceivingOfficer] = useState(user?.full_name ?? "");
  const [evRemarks, setEvRemarks] = useState("");
  const [evFile, setEvFile] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);
  const [autoParsing, setAutoParsing] = useState(false);
  const [timeline, setTimeline] = useState<{id:string;category:string;timestamp:string;actor:string;activity:string;path:string|null}[]>([]);
  const [tasks, setTasks] = useState<{id:string;title:string;status:string;priority:string;due_at:string|null}[]>([]);
  const [checklist, setChecklist] = useState<{id:string;category:string;status:string;notes:string|null;evidence_id:string|null}[]>([]);
  const [taskTitle, setTaskTitle] = useState("");
  const [taskDescription, setTaskDescription] = useState("");
  const [taskPriority, setTaskPriority] = useState("MEDIUM");
  const [taskAssignee, setTaskAssignee] = useState("");
  const [taskDue, setTaskDue] = useState("");
  const [taskStatusFilter, setTaskStatusFilter] = useState("");
  const [taskPriorityFilter, setTaskPriorityFilter] = useState("");
  const [taskAssigneeFilter, setTaskAssigneeFilter] = useState("");
  const [checkCategory, setCheckCategory] = useState("Complaint and initial report");
  const [checkNotes, setCheckNotes] = useState("");
  const [checkEvidenceId, setCheckEvidenceId] = useState("");
  const [checklistProgress, setChecklistProgress] = useState({total:0,completed:0,completion_percent:0,missing_categories:[] as string[]});
  const [timelineCategory, setTimelineCategory] = useState("");
  const [timelinePage, setTimelinePage] = useState(1);
  const [timelineTotal, setTimelineTotal] = useState(0);
  const [timelineLoading, setTimelineLoading] = useState(false);
  const [geoEvents, setGeoEvents] = useState<{id:string;latitude:number;longitude:number;timestamp:string|null;record_type:string;source_evidence_id:string;source_row_number:number;validation_status:string;location_basis:string}[]>([]);
  const [geoCategory, setGeoCategory] = useState("");
  const [geoStart, setGeoStart] = useState("");
  const [geoEnd, setGeoEnd] = useState("");
  const [selectedGeoId, setSelectedGeoId] = useState<string | null>(null);
  const [handovers, setHandovers] = useState<{id:string;sender_user_id:string;receiver_user_id:string;summary:string;created_at:string;acknowledged_at:string|null}[]>([]);
  const [handoverReceiver, setHandoverReceiver] = useState("");
  const [handoverNotes, setHandoverNotes] = useState("");
  const [taskCommentTask, setTaskCommentTask] = useState<string | null>(null);
  const [taskComments, setTaskComments] = useState<{id:string;author_user_id:string;author_name:string;comment_text:string;created_at:string}[]>([]);
  const [taskCommentDraft, setTaskCommentDraft] = useState("");
  const [summaryGenerating, setSummaryGenerating] = useState(false);

  const handleEvidenceFilePick = (file: File | null) => {
    setEvFile(file);
    if (!file) return;
    const lower = file.name.toLowerCase();
    if (!evTitle) {
      setEvTitle(file.name.replace(/\.[^.]+$/, "").replace(/[_-]+/g, " "));
    }
    if (!evDesc) {
      setEvDesc(`Uploaded evidence file: ${file.name}`);
    }
    if (lower.includes("ipdr")) {
      setEvCategory("TELECOM");
      setEvType("IPDR");
      if (!evSourceOrg) setEvSourceOrg("Demo ISP");
    } else if (lower.includes("caf")) {
      setEvCategory("TELECOM");
      setEvType("CAF");
      if (!evSourceOrg) setEvSourceOrg("Demo Telecom");
    } else if (lower.includes("tower")) {
      setEvCategory("TELECOM");
      setEvType("Tower / Location Records");
      if (!evSourceOrg) setEvSourceOrg("Demo Telecom");
    } else if (lower.includes("cdr")) {
      setEvCategory("TELECOM");
      setEvType("CDR");
      if (!evSourceOrg) setEvSourceOrg("Demo Telecom");
    } else if (lower.includes("bank")) {
      setEvCategory("FINANCIAL");
      setEvType("Bank Statements");
      if (!evSourceOrg) setEvSourceOrg("Demo Bank");
    } else if (lower.includes("upi")) {
      setEvCategory("FINANCIAL");
      setEvType("UPI Transaction Records");
      if (!evSourceOrg) setEvSourceOrg("Demo UPI / NPCI");
    }
  };

  const loadWorkspace = useCallback(async () => {
    if (!id) return;
    try {
      const taskParams = new URLSearchParams();
      if (taskStatusFilter) taskParams.set("status",taskStatusFilter);
      if (taskPriorityFilter) taskParams.set("priority",taskPriorityFilter);
      if (taskAssigneeFilter) taskParams.set("assigned_to_user_id",taskAssigneeFilter);
      const [c, ev, ts, cl, hs] = await Promise.all([
        apiRequest<CaseDetailData>(`/police/cases/${id}`),
        apiRequest<EvidenceListItem[]>(`/police/cases/${id}/evidence`),
        apiRequest<typeof tasks>(`/police/cases/${id}/tasks?${taskParams}`),
        apiRequest<{items:typeof checklist;total:number;completed:number;completion_percent:number;missing_categories:string[]}>(`/police/cases/${id}/checklist`),
        apiRequest<typeof handovers>(`/police/cases/${id}/handovers`),
      ]);
      setCaseData(c);
      setNewStatus(c.status);
      setEvidenceList(ev);
      setTasks(ts); setChecklist(cl.items); setChecklistProgress(cl); setHandovers(hs);
      setTaskAssignee((value)=>value || c.assignments.find((a)=>a.is_active && a.io_user_id===user?.id)?.io_user_id || c.assignments.find((a)=>a.is_active)?.io_user_id || "");
      setHandoverReceiver((value)=>value || c.assignments.find((a)=>a.is_active && a.io_user_id!==user?.id)?.io_user_id || "");
      setError(null);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load case workspace.");
    } finally {
      setLoading(false);
    }
  }, [id, user?.id, taskStatusFilter, taskPriorityFilter, taskAssigneeFilter]);

  useEffect(() => {
    if (!id) return;
    let active = true; setTimelineLoading(true);
    const params = new URLSearchParams({page:String(timelinePage),page_size:"20"});
    if (timelineCategory) params.set("category",timelineCategory);
    apiRequest<{items:typeof timeline;total:number}>(`/police/cases/${id}/timeline?${params}`)
      .then((result)=>{if(active){setTimeline(result.items);setTimelineTotal(result.total);}})
      .catch((err:Error)=>{if(active)setError(err.message);})
      .finally(()=>{if(active)setTimelineLoading(false);});
    return ()=>{active=false;};
  }, [id,timelineCategory,timelinePage]);

  useEffect(() => {
    if (!id) return;
    let active = true;
    const params = new URLSearchParams();
    if (geoStart) params.set("start",new Date(geoStart).toISOString());
    if (geoEnd) params.set("end",new Date(geoEnd).toISOString());
    apiRequest<{items:typeof geoEvents}>(`/police/cases/${id}/geo-events?${params}`)
      .then((result)=>{if(active)setGeoEvents(result.items);})
      .catch((err:Error)=>{if(active)setError(err.message);});
    return ()=>{active=false;};
  },[id,geoStart,geoEnd]);

  const createTask = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!id || !user || !taskTitle.trim()) return;
    try {
      await apiRequest(`/police/cases/${id}/tasks`, {method:"POST", body:JSON.stringify({assigned_to_user_id:taskAssignee||user.id,title:taskTitle.trim(),description:taskDescription.trim(),priority:taskPriority,due_at:taskDue?new Date(taskDue).toISOString():null})});
      setTaskTitle(""); setTaskDescription(""); setTaskDue(""); await loadWorkspace(); setFeedback("Investigation task created.");
    } catch (err) { setError(err instanceof ApiError ? err.message : "Could not create task."); }
  };

  const saveChecklist = async (status: string) => {
    if (!id) return;
    try { await apiRequest(`/police/cases/${id}/checklist`, {method:"PUT",body:JSON.stringify({category:checkCategory,status,notes:checkNotes||null,evidence_id:checkEvidenceId||null})}); await loadWorkspace(); setFeedback("Checklist updated."); }
    catch (err) { setError(err instanceof ApiError ? err.message : "Could not update checklist."); }
  };

  const updateTask = async (taskId:string, update:Record<string,unknown>) => {
    try { await apiRequest(`/police/tasks/${taskId}`,{method:"PATCH",body:JSON.stringify(update)}); await loadWorkspace(); }
    catch(err){setError(err instanceof ApiError?err.message:"Task update failed.");}
  };

  const toggleTaskComments = async (taskId:string) => {
    if(taskCommentTask===taskId){setTaskCommentTask(null);return;}
    try { const rows=await apiRequest<typeof taskComments>(`/police/tasks/${taskId}/comments`); setTaskComments(rows); setTaskCommentTask(taskId); }
    catch(err){setError(err instanceof ApiError?err.message:"Task comments could not be loaded.");}
  };

  const addTaskComment = async (event:React.FormEvent) => {
    event.preventDefault(); if(!taskCommentTask||!taskCommentDraft.trim())return;
    try { const taskId=taskCommentTask; await apiRequest(`/police/tasks/${taskId}/comments`,{method:"POST",body:JSON.stringify({comment_text:taskCommentDraft})}); setTaskCommentDraft(""); setTaskComments(await apiRequest<typeof taskComments>(`/police/tasks/${taskId}/comments`)); }
    catch(err){setError(err instanceof ApiError?err.message:"Comment could not be saved.");}
  };

  const createHandover = async (event:React.FormEvent) => {
    event.preventDefault(); if(!id||!handoverReceiver)return;
    try { await apiRequest(`/police/cases/${id}/handovers`,{method:"POST",body:JSON.stringify({receiver_user_id:handoverReceiver,investigator_notes:handoverNotes||null})}); setHandoverNotes(""); await loadWorkspace(); setFeedback("Case handover generated and sent to the assigned investigator."); }
    catch(err){setError(err instanceof ApiError?err.message:"Handover could not be created.");}
  };

  const acknowledgeHandover = async (handoverId:string) => {
    try { await apiRequest(`/police/handovers/${handoverId}/acknowledge`,{method:"POST"}); await loadWorkspace(); setFeedback("Handover acknowledged."); }
    catch(err){setError(err instanceof ApiError?err.message:"Handover acknowledgement failed.");}
  };

  const filteredGeoEvents = geoEvents.filter((event)=>!geoCategory||event.record_type===geoCategory);

  const generateSummaryPdf = async () => {
    if (!id) return;
    setSummaryGenerating(true); setError(null); setFeedback(null);
    try {
      const report = await apiRequest<ReportDetailData>(`/police/cases/${id}/reports`, {method:"POST",body:JSON.stringify({report_type:"INVESTIGATION_SUMMARY"})});
      window.location.assign(`/api/v1/police/reports/${report.id}/download`);
      setFeedback(`Generated ${report.report_reference}. PDF download started.`);
    } catch (err) { setError(err instanceof ApiError ? err.message : "Case summary PDF could not be generated."); }
    finally { setSummaryGenerating(false); }
  };

  useEffect(() => {
    void loadWorkspace();
  }, [loadWorkspace]);

  useEffect(() => {
    if (user?.full_name && !evReceivingOfficer) {
      setEvReceivingOfficer(user.full_name);
    }
  }, [user, evReceivingOfficer]);

  const handleAutoParseAll = async () => {
    if (!id) return;
    setAutoParsing(true);
    setError(null);
    setFeedback(null);
    try {
      const runs = await apiRequest<{ parser_type: string; status: string }[]>(
        `/police/cases/${id}/evidence/auto-process-all`,
        { method: "POST" }
      );
      if (runs.length === 0) {
        setFeedback(
          "All structured evidence files are already processed (or require manual mapping)."
        );
      } else {
        setFeedback(`Auto-parsed ${runs.length} evidence file(s) successfully.`);
      }
      await loadWorkspace();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Auto-parsing failed.");
    } finally {
      setAutoParsing(false);
    }
  };

  const handleStatusUpdate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!id) return;
    setError(null);
    setFeedback(null);
    try {
      await apiRequest(`/police/cases/${id}/status`, {
        method: "PATCH",
        body: JSON.stringify({ status: newStatus, reason: statusReason || null }),
      });
      setStatusReason("");
      setFeedback(`Case status updated to ${newStatus}.`);
      await loadWorkspace();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to update status.");
    }
  };

  const handleAddNote = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!id || !noteText.trim()) return;
    setError(null);
    setFeedback(null);
    try {
      await apiRequest(`/police/cases/${id}/notes`, {
        method: "POST",
        body: JSON.stringify({ category: noteCategory || null, note_text: noteText }),
      });
      setNoteCategory("");
      setNoteText("");
      setFeedback("Confidential investigation note added.");
      await loadWorkspace();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to add note.");
    }
  };

  const handleEvidenceUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!id || !evFile) return;
    setUploading(true);
    setError(null);
    setFeedback(null);
    try {
      const fd = new FormData();
      fd.append("title", evTitle);
      fd.append("category", evCategory);
      fd.append("evidence_type", evType);
      fd.append("description", evDesc);
      fd.append("source_organization", evSourceOrg);
      if (evSourceRef) fd.append("source_reference_number", evSourceRef);
      fd.append("date_received", new Date(evDateReceived).toISOString());
      fd.append("receiving_officer_name", evReceivingOfficer || user?.full_name || "Officer");
      if (evRemarks) fd.append("remarks", evRemarks);
      fd.append("file", evFile);

      const created = await apiUpload<EvidenceListItem>(`/police/cases/${id}/evidence`, fd);
      setEvTitle("");
      setEvDesc("");
      setEvSourceOrg("");
      setEvSourceRef("");
      setEvRemarks("");
      setEvFile(null);
      setFeedback(
        `Evidence ${created.evidence_number} uploaded and hashed (SHA-256: ${created.original_sha256.slice(0, 16)}...).`
      );
      await loadWorkspace();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Evidence upload failed.");
    } finally {
      setUploading(false);
    }
  };

  return (
    <PortalLayout
      portalTitle="Case Workspace"
      portalSubtitle="Case Management & Digital Evidence Intake"
    >
      <div className="space-y-6">
        <PageHeader
          title={caseData ? `${caseData.case_number} — ${caseData.title}` : "Case Workspace"}
          description="Upload digital evidence, process telecom and financial records, and track case progress."
          actions={
            <div className="flex flex-wrap gap-2"><button type="button" disabled={summaryGenerating} onClick={()=>void generateSummaryPdf()} className="rounded-xl bg-forest-700 px-3.5 py-2 text-xs font-semibold text-white disabled:opacity-60">{summaryGenerating?"Generating PDF…":"Download case summary PDF"}</button><Link
              to="/police/cases"
              className="inline-flex items-center gap-1.5 rounded-xl border border-[#DCE6E0] bg-white px-3.5 py-2 text-xs font-semibold text-ink-900 hover:bg-forest-50"
            ><ArrowLeft className="h-3.5 w-3.5" />All Cases</Link></div>
          }
        />

        {id && (
          <CaseProgressTracker
            caseId={id}
            activeStep="overview"
            evidenceCount={evidenceList.length}
          />
        )}

        {loading && <div className="text-sm text-ink-500">Loading case workspace...</div>}
        {error && <ErrorAlert message={error} />}
        {feedback && <SuccessAlert message={feedback} />}

        {caseData && (
          <>
            <div className="grid gap-4 xl:grid-cols-2">
              <section className="rounded-2xl border border-[#DCE6E0] bg-white p-4 shadow-card">
                <h3 className="text-sm font-bold">Investigation tasks</h3>
                <form onSubmit={(event)=>void createTask(event)} className="mt-3 grid gap-2 sm:grid-cols-2">
                  <input aria-label="New task title" required minLength={3} value={taskTitle} onChange={(event)=>setTaskTitle(event.target.value)} placeholder="Task title" className="rounded-lg border px-2 py-2 text-xs"/>
                  <select aria-label="Assigned investigator" value={taskAssignee} onChange={(event)=>setTaskAssignee(event.target.value)} className="rounded-lg border px-2 py-2 text-xs">{caseData.assignments.filter((a)=>a.is_active).map((a)=><option key={a.io_user_id} value={a.io_user_id}>{a.io_full_name}</option>)}</select>
                  <input aria-label="Task description" value={taskDescription} onChange={(event)=>setTaskDescription(event.target.value)} placeholder="Task description" className="rounded-lg border px-2 py-2 text-xs"/>
                  <select aria-label="Task priority" value={taskPriority} onChange={(event)=>setTaskPriority(event.target.value)} className="rounded-lg border px-2 py-2 text-xs"><option>LOW</option><option>MEDIUM</option><option>HIGH</option><option>CRITICAL</option></select>
                  <input aria-label="Task due date" type="datetime-local" value={taskDue} onChange={(event)=>setTaskDue(event.target.value)} className="rounded-lg border px-2 py-2 text-xs"/>
                  <button className="rounded-lg bg-forest-700 px-3 text-xs font-semibold text-white">Create task</button>
                </form>
                <div className="mt-3 grid gap-2 sm:grid-cols-3"><select aria-label="Filter tasks by investigator" value={taskAssigneeFilter} onChange={(event)=>setTaskAssigneeFilter(event.target.value)} className="rounded border px-2 py-1 text-xs"><option value="">All assigned investigators</option>{caseData.assignments.filter((a)=>a.is_active).map((a)=><option key={a.io_user_id} value={a.io_user_id}>{a.io_full_name}</option>)}</select><select aria-label="Filter tasks by priority" value={taskPriorityFilter} onChange={(event)=>setTaskPriorityFilter(event.target.value)} className="rounded border px-2 py-1 text-xs"><option value="">All priorities</option><option>LOW</option><option>MEDIUM</option><option>HIGH</option><option>CRITICAL</option></select><select aria-label="Filter tasks by status" value={taskStatusFilter} onChange={(event)=>setTaskStatusFilter(event.target.value)} className="rounded border px-2 py-1 text-xs"><option value="">All statuses</option><option>PENDING</option><option>IN_PROGRESS</option><option>COMPLETED</option><option>CANCELLED</option></select></div>
                <ul className="mt-3 space-y-2">{tasks.length===0?<li className="text-xs text-ink-500">No tasks recorded.</li>:tasks.map((task)=><li key={task.id} className="rounded-lg bg-forest-50 p-2 text-xs"><div className="flex flex-wrap items-center justify-between gap-2"><b>{task.title}</b><span>{task.due_at&&new Date(task.due_at)<new Date()&&task.status!=="COMPLETED"&&<b className="mr-2 text-red-700">Overdue</b>}{task.due_at&&<time className="mr-2 text-ink-500">Due {new Date(task.due_at).toLocaleString()}</time>}</span></div><div className="mt-2 flex flex-wrap gap-2"><select aria-label={`Status for ${task.title}`} value={task.status} onChange={(event)=>void updateTask(task.id,{status:event.target.value})} className="rounded border px-2 py-1"><option>PENDING</option><option>IN_PROGRESS</option><option>COMPLETED</option><option>CANCELLED</option></select><select aria-label={`Priority for ${task.title}`} value={task.priority} onChange={(event)=>void updateTask(task.id,{priority:event.target.value})} className="rounded border px-2 py-1"><option>LOW</option><option>MEDIUM</option><option>HIGH</option><option>CRITICAL</option></select><button type="button" onClick={()=>void toggleTaskComments(task.id)} className="rounded border px-2 py-1">Comments</button></div>{taskCommentTask===task.id&&<div className="mt-2 border-t border-[#DCE6E0] pt-2"><ul className="space-y-1">{taskComments.map((comment)=><li key={comment.id}><b>{comment.author_name}</b>: {comment.comment_text} <time className="text-[10px] text-ink-500">· {new Date(comment.created_at).toLocaleString()}</time></li>)}</ul><form onSubmit={(event)=>void addTaskComment(event)} className="mt-2 flex gap-2"><input value={taskCommentDraft} onChange={(event)=>setTaskCommentDraft(event.target.value)} maxLength={4000} required placeholder="Add task comment" className="min-w-0 flex-1 rounded border px-2 py-1"/><button className="rounded bg-forest-700 px-2 text-white">Add</button></form></div>}</li>)}</ul>
              </section>
              <section className="rounded-2xl border border-[#DCE6E0] bg-white p-4 shadow-card">
                <h3 className="text-sm font-bold">Evidence collection checklist</h3><p className="mt-1 text-xs text-ink-500">{checklistProgress.completed}/{checklistProgress.total} categories addressed ({checklistProgress.completion_percent}%). Categories are case-specific; checklist status does not verify evidence.</p><progress className="mt-2 w-full accent-[#C69A35]" max={100} value={checklistProgress.completion_percent}/>
                <div className="mt-3 grid gap-2 sm:grid-cols-2"><input aria-label="Checklist category" value={checkCategory} onChange={(event)=>setCheckCategory(event.target.value)} className="rounded-lg border px-2 py-2 text-xs"/><select aria-label="Linked case evidence" value={checkEvidenceId} onChange={(event)=>setCheckEvidenceId(event.target.value)} className="rounded-lg border px-2 py-2 text-xs"><option value="">No linked evidence</option>{evidenceList.map((ev)=><option key={ev.id} value={ev.id}>{ev.evidence_number} · {ev.title}</option>)}</select><input aria-label="Checklist note" value={checkNotes} onChange={(event)=>setCheckNotes(event.target.value)} placeholder="Optional note" className="rounded-lg border px-2 py-2 text-xs"/><div className="flex gap-2"><button onClick={()=>void saveChecklist("COLLECTED")} className="rounded-lg bg-forest-700 px-3 text-xs font-semibold text-white">Collected</button><button onClick={()=>void saveChecklist("PENDING")} className="rounded-lg border px-2 text-[11px]">Pending</button><button onClick={()=>void saveChecklist("NOT_APPLICABLE")} className="rounded-lg border px-2 text-[11px]">N/A</button></div></div>
                <ul className="mt-3 max-h-36 space-y-1 overflow-auto">{checklist.map((item)=><li key={item.id} className="text-xs">{item.category} <span className="text-ink-500">· {item.status}</span>{item.evidence_id&&<Link className="ml-2 text-forest-700 underline" to={`/police/evidence/${item.evidence_id}`}>linked evidence</Link>}{item.notes&&<span className="ml-2">{item.notes}</span>}</li>)}</ul>{checklistProgress.missing_categories.length>0&&<p className="mt-2 text-[10px] text-amber-800">Pending: {checklistProgress.missing_categories.join(", ")}</p>}
              </section>
              <section className="rounded-2xl border border-[#DCE6E0] bg-white p-4 shadow-card"><div className="flex flex-wrap items-center justify-between gap-2"><h3 className="text-sm font-bold">Case activity timeline</h3><select aria-label="Filter timeline category" value={timelineCategory} onChange={(event)=>{setTimelineCategory(event.target.value);setTimelinePage(1);}} className="rounded border px-2 py-1 text-xs"><option value="">All activity</option><option value="case">Case</option><option value="case_status">Status</option><option value="evidence">Evidence</option><option value="assignment">Assignments</option><option value="note">Notes</option><option value="task">Tasks</option><option value="review">APCI reviews</option><option value="intelligence_review">Intelligence review</option><option value="intelligence">Intelligence runs</option><option value="handover">Handovers</option></select></div>{timelineLoading?<p className="mt-3 text-xs text-ink-500">Loading activity…</p>:timeline.length===0?<p className="mt-3 text-xs text-ink-500">No activity recorded for this filter.</p>:<ul className="mt-3 max-h-56 space-y-2 overflow-auto">{timeline.map((item)=><li key={`${item.category}-${item.id}`} className="border-l-2 border-[#C69A35] pl-2 text-xs"><p>{item.activity}</p><p className="text-[10px] text-ink-500">{item.actor} · {new Date(item.timestamp).toLocaleString()} {item.path&&<Link to={item.path} className="ml-1 text-forest-700 underline">Open source</Link>}</p></li>)}</ul>}<div className="mt-2 flex items-center justify-between text-xs"><span>{timelineTotal} events</span><div className="flex gap-2"><button disabled={timelinePage<=1} onClick={()=>setTimelinePage((page)=>page-1)} className="rounded border px-2 py-1 disabled:opacity-40">Previous</button><span>Page {timelinePage}</span><button disabled={timelinePage*20>=timelineTotal} onClick={()=>setTimelinePage((page)=>page+1)} className="rounded border px-2 py-1 disabled:opacity-40">Next</button></div></div></section>
              <section className="rounded-2xl border border-[#DCE6E0] bg-white p-4 shadow-card"><h3 className="text-sm font-bold">Geographic activity (recorded coordinates)</h3><p className="mt-1 text-[11px] text-ink-500">Markers use coordinates stored with source records. They do not represent inferred person locations.</p><div className="mt-3 grid gap-2 sm:grid-cols-3"><input aria-label="Start date" type="datetime-local" value={geoStart} onChange={(event)=>setGeoStart(event.target.value)} className="rounded border px-2 py-1 text-xs"/><input aria-label="End date" type="datetime-local" value={geoEnd} onChange={(event)=>setGeoEnd(event.target.value)} className="rounded border px-2 py-1 text-xs"/><select aria-label="Event category" value={geoCategory} onChange={(event)=>setGeoCategory(event.target.value)} className="rounded border px-2 py-1 text-xs"><option value="">All event categories</option>{Array.from(new Set(geoEvents.map((event)=>event.record_type))).map((category)=><option key={category}>{category}</option>)}</select></div>{filteredGeoEvents.length===0?<p className="mt-4 rounded-lg bg-forest-50 p-5 text-center text-xs text-ink-500">No evidence-backed events with coordinates match these filters.</p>:<><svg viewBox="0 0 900 360" role="img" aria-label="Interactive plot of recorded event coordinates" className="mt-3 h-56 w-full rounded-lg border bg-[#F8FAFC]"><rect x="0" y="0" width="900" height="360" fill="#F8FAFC"/>{[1,2,3,4].map((n)=><line key={`h${n}`} x1="0" x2="900" y1={n*72} y2={n*72} stroke="#DCE3EC"/>)}{[1,2,3,4,5,6,7,8,9,10,11].map((n)=><line key={`v${n}`} y1="0" y2="360" x1={n*75} x2={n*75} stroke="#DCE3EC"/>)}{(()=>{const latitudes=filteredGeoEvents.map((event)=>event.latitude),longitudes=filteredGeoEvents.map((event)=>event.longitude);const minLat=Math.min(...latitudes),maxLat=Math.max(...latitudes),minLon=Math.min(...longitudes),maxLon=Math.max(...longitudes);return filteredGeoEvents.map((event,index)=>{const x=maxLon===minLon?450:40+((event.longitude-minLon)/(maxLon-minLon))*820;const y=maxLat===minLat?180:320-((event.latitude-minLat)/(maxLat-minLat))*280;return <circle key={event.id} cx={x} cy={y} r={selectedGeoId===event.id?9:6} fill={event.validation_status==="VALID"?"#C69A35":"#64748b"} stroke="#101D32" role="button" tabIndex={0} aria-label={`${event.record_type} event ${index+1}`} onClick={()=>setSelectedGeoId(event.id)} onKeyDown={(keyEvent)=>{if(keyEvent.key==="Enter"||keyEvent.key===" ")setSelectedGeoId(event.id);}}/>;});})()}</svg>{(()=>{const selected=filteredGeoEvents.find((event)=>event.id===selectedGeoId);return selected&&<div className="mt-2 rounded-lg border border-[#DCE6E0] bg-forest-50 p-2 text-xs"><b>Selected source event:</b> {selected.record_type} · {selected.timestamp?new Date(selected.timestamp).toLocaleString():"Timestamp unavailable"} · {selected.validation_status} · <Link to={`/police/evidence/${selected.source_evidence_id}`} className="text-forest-700 underline">Open evidence row {selected.source_row_number}</Link></div>;})()}<ul className="mt-2 max-h-36 space-y-1 overflow-auto">{filteredGeoEvents.map((event)=><li key={event.id} className={`rounded p-2 text-xs ${selectedGeoId===event.id?"bg-[#F5F0E3]":"bg-forest-50"}`}><button onClick={()=>setSelectedGeoId(event.id)} className="text-left"><b>{event.record_type}</b> · {event.timestamp?new Date(event.timestamp).toLocaleString():"Timestamp unavailable"} · {event.location_basis} location · {event.latitude.toFixed(5)}, {event.longitude.toFixed(5)}</button> <Link to={`/police/evidence/${event.source_evidence_id}`} className="ml-1 text-forest-700 underline">Evidence row {event.source_row_number}</Link></li>)}</ul></>}</section>
              <section className="rounded-2xl border border-[#DCE6E0] bg-white p-4 shadow-card xl:col-span-2"><h3 className="text-sm font-bold">Case handovers</h3><p className="mt-1 text-xs text-ink-500">A handover summarizes current records. It does not change case assignment or permissions.</p><form onSubmit={(event)=>void createHandover(event)} className="mt-3 grid gap-2 sm:grid-cols-[1fr_2fr_auto]"><select aria-label="Receiving investigator" required value={handoverReceiver} onChange={(event)=>setHandoverReceiver(event.target.value)} className="rounded-lg border px-2 py-2 text-xs"><option value="">Select receiving investigator</option>{caseData.assignments.filter((a)=>a.is_active&&a.io_user_id!==user?.id).map((a)=><option key={a.io_user_id} value={a.io_user_id}>{a.io_full_name}</option>)}</select><textarea value={handoverNotes} onChange={(event)=>setHandoverNotes(event.target.value)} maxLength={12000} rows={2} placeholder="Optional handover context" className="rounded-lg border px-2 py-2 text-xs"/><button className="rounded-lg bg-forest-700 px-3 py-2 text-xs font-semibold text-white">Prepare handover</button></form><ul className="mt-3 space-y-2">{handovers.length===0?<li className="text-xs text-ink-500">No handovers recorded.</li>:handovers.map((handover)=><li key={handover.id} className="rounded-lg bg-forest-50 p-3 text-xs"><p><b>{caseData.assignments.find((a)=>a.io_user_id===handover.sender_user_id)?.io_full_name??"Sender"}</b> → {caseData.assignments.find((a)=>a.io_user_id===handover.receiver_user_id)?.io_full_name??"Receiver"} · {handover.acknowledged_at?"Acknowledged":"Pending acknowledgement"}</p><p className="mt-1 max-h-24 overflow-auto whitespace-pre-wrap text-ink-700">{handover.summary}</p><div className="mt-2 flex gap-2"><a href={`/api/v1/police/handovers/${handover.id}/download`} className="rounded border bg-white px-2 py-1">Export PDF</a>{handover.receiver_user_id===user?.id&&!handover.acknowledged_at&&<button onClick={()=>void acknowledgeHandover(handover.id)} className="rounded bg-forest-700 px-2 py-1 text-white">Acknowledge</button>}</div></li>)}</ul></section>
            </div>
            <div className="flex flex-wrap gap-2"><Link to={`/police/cases/${id}/reports`} className="rounded-xl bg-forest-700 px-3 py-2 text-xs font-semibold text-white">Case reports and PDF export</Link><Link to={`/police/cases/${id}/intelligence`} className="rounded-xl border border-[#DCE6E0] bg-white px-3 py-2 text-xs font-semibold">Intelligence analysis</Link></div>
            {/* Case Overview & Status Controls */}
            <div className="rounded-2xl border border-[#DCE6E0] bg-white p-6 shadow-card">
              <div className="flex flex-wrap items-center justify-between gap-4">
                <div>
                  <div className="flex flex-wrap items-center gap-2.5">
                    <span className="rounded-full border border-emerald-200 bg-forest-100 px-3 py-0.5 text-xs font-semibold text-forest-700">
                      {caseData.status}
                    </span>
                    <span className="text-xs text-ink-500">
                      Origin Complaint:{" "}
                      <Link
                        to={`/police/complaints/${caseData.origin_complaint_id}`}
                        className="font-mono font-semibold text-forest-700 hover:underline"
                      >
                        {caseData.origin_complaint_ref}
                      </Link>
                    </span>
                    <span className="text-xs text-ink-500">• District: {caseData.district}</span>
                    <span className="text-xs text-ink-500">
                      • Evidence Items: {caseData.evidence_count}
                    </span>
                  </div>
                </div>

                <form onSubmit={handleStatusUpdate} className="flex flex-wrap items-center gap-2">
                  <select
                    value={newStatus}
                    onChange={(e) => setNewStatus(e.target.value as CaseStatus)}
                    className="rounded-xl border border-[#DCE6E0] bg-forest-50 px-3 py-2 text-xs text-ink-900 outline-none focus:border-forest-700"
                  >
                    {CASE_STATUS_OPTIONS.map((s) => (
                      <option key={s} value={s}>
                        {s}
                      </option>
                    ))}
                  </select>
                  <input
                    type="text"
                    value={statusReason}
                    onChange={(e) => setStatusReason(e.target.value)}
                    placeholder="Reason (required for ON_HOLD / CLOSED)"
                    className="rounded-xl border border-[#DCE6E0] bg-forest-50 px-3 py-2 text-xs text-ink-900 outline-none focus:border-forest-700"
                  />
                  <button
                    type="submit"
                    className="rounded-xl bg-forest-700 px-3.5 py-2 text-xs font-semibold text-white hover:bg-forest-900"
                  >
                    Update Status
                  </button>
                </form>
              </div>
              <p className="mt-4 rounded-xl border border-[#DCE6E0] bg-forest-50 p-3.5 text-xs leading-relaxed text-ink-700">
                {caseData.origin_complaint_summary}
              </p>
            </div>

            <div className="grid gap-6 lg:grid-cols-3">
              {/* Evidence Inventory + Intake (2 cols) */}
              <div className="space-y-6 lg:col-span-2">
                {/* Evidence Inventory */}
                <div className="rounded-2xl border border-[#DCE6E0] bg-white p-6 shadow-card">
                  <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
                    <h3 className="flex items-center gap-2 text-sm font-bold text-ink-900">
                      <Shield className="h-4 w-4 text-forest-700" />
                      Evidence Inventory ({evidenceList.length})
                      <InfoTooltip text="All uploaded evidence files are hashed with SHA-256 and stored read-only." />
                    </h3>
                    {evidenceList.length > 0 && (
                      <button
                        type="button"
                        disabled={autoParsing}
                        onClick={handleAutoParseAll}
                        className="inline-flex items-center gap-1.5 rounded-xl bg-forest-700 px-3.5 py-2 text-xs font-semibold text-white hover:bg-forest-900 disabled:opacity-50"
                      >
                        <Sparkles className="h-3.5 w-3.5" />
                        {autoParsing ? "Auto-Parsing..." : "Auto-Parse All Unprocessed"}
                      </button>
                    )}
                  </div>
                  {evidenceList.length === 0 ? (
                    <EmptyState
                      title="No digital evidence uploaded yet"
                      description="Use the Digital Evidence Intake form below to upload CDR, IPDR, CAF, bank statements, or supporting files."
                    />
                  ) : (
                    <div className="space-y-2.5">
                      {evidenceList.map((ev) => (
                        <div
                          key={ev.id}
                          className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[#DCE6E0] bg-forest-50/70 p-3.5 text-xs"
                        >
                          <div>
                            <div className="flex items-center gap-2">
                              <span className="font-mono font-bold text-forest-700">
                                {ev.evidence_number}
                              </span>
                              <span className="rounded-md bg-white px-2 py-0.5 text-[10px] font-medium text-ink-700 border border-[#DCE6E0]">
                                {ev.category} / {ev.evidence_type}
                              </span>
                            </div>
                            <div className="mt-1 font-semibold text-ink-900">{ev.title}</div>
                            <div className="mt-0.5 text-[11px] text-ink-500">
                              {ev.original_filename} • {ev.source_organization} • SHA-256:{" "}
                              <span className="font-mono">{ev.original_sha256.slice(0, 16)}...</span>
                            </div>
                          </div>
                          <div className="flex gap-2">
                            <Link
                              to={`/police/evidence/${ev.id}/process`}
                              className="inline-flex items-center gap-1 rounded-lg bg-forest-700 px-3 py-1.5 text-[11px] font-semibold text-white hover:bg-forest-900"
                            >
                              Parse &amp; Normalise
                            </Link>
                            <Link
                              to={`/police/evidence/${ev.id}`}
                              className="inline-flex items-center gap-1 rounded-lg border border-[#DCE6E0] bg-white px-3 py-1.5 text-[11px] font-semibold text-ink-900 hover:bg-forest-50"
                            >
                              <FileText className="h-3.5 w-3.5 text-forest-700" />
                              Inspect &amp; Custody
                            </Link>
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                {/* Evidence Intake Form */}
                <div className="rounded-2xl border border-[#DCE6E0] bg-white p-6 shadow-card">
                  <h3 className="mb-1 flex items-center gap-2 text-sm font-bold text-ink-900">
                    <Upload className="h-4 w-4 text-forest-700" />
                    Digital Evidence Intake
                  </h3>
                  <p className="mb-4 text-xs text-ink-500">
                    Pick a file first to auto-fill category and title. Originals are hashed with
                    SHA-256 and preserved read-only in the vault.
                  </p>

                  <form onSubmit={handleEvidenceUpload} className="grid gap-3 sm:grid-cols-2">
                    <div className="sm:col-span-2">
                      <label className="mb-1 block text-xs font-medium text-ink-700">
                        Evidence File (CSV, XLSX, PDF, PNG, JPG, TXT, JSON, EML)
                      </label>
                      <input
                        type="file"
                        required
                        accept=".csv,.tsv,.txt,.json,.eml,.pdf,.png,.jpg,.jpeg,.xlsx,.xls"
                        onChange={(e) => handleEvidenceFilePick(e.target.files?.[0] ?? null)}
                        className="w-full rounded-xl border border-dashed border-[#C7D8CE] bg-forest-50 px-3 py-2.5 text-xs text-ink-700"
                      />
                    </div>
                    <div className="sm:col-span-2">
                      <label className="mb-1 block text-xs font-medium text-ink-700">
                        Evidence Title
                      </label>
                      <input
                        type="text"
                        required
                        minLength={3}
                        value={evTitle}
                        onChange={(e) => setEvTitle(e.target.value)}
                        placeholder="e.g. Airtel CDR for Suspect MSISDN"
                        className="w-full rounded-xl border border-[#DCE6E0] bg-forest-50 px-3 py-2 text-xs text-ink-900 outline-none focus:border-forest-700"
                      />
                    </div>
                    <div>
                      <label className="mb-1 block text-xs font-medium text-ink-700">
                        Category
                      </label>
                      <select
                        value={evCategory}
                        onChange={(e) => {
                          const cat = e.target.value as EvidenceCategory;
                          setEvCategory(cat);
                          setEvType(EVIDENCE_TYPES_BY_CATEGORY[cat][0]);
                        }}
                        className="w-full rounded-xl border border-[#DCE6E0] bg-forest-50 px-3 py-2 text-xs text-ink-900 outline-none focus:border-forest-700"
                      >
                        <option value="TELECOM">TELECOM</option>
                        <option value="FINANCIAL">FINANCIAL</option>
                        <option value="DIGITAL">DIGITAL</option>
                      </select>
                    </div>
                    <div>
                      <label className="mb-1 block text-xs font-medium text-ink-700">
                        Evidence Type
                      </label>
                      <select
                        value={evType}
                        onChange={(e) => setEvType(e.target.value)}
                        className="w-full rounded-xl border border-[#DCE6E0] bg-forest-50 px-3 py-2 text-xs text-ink-900 outline-none focus:border-forest-700"
                      >
                        {EVIDENCE_TYPES_BY_CATEGORY[evCategory].map((t) => (
                          <option key={t} value={t}>
                            {t}
                          </option>
                        ))}
                      </select>
                    </div>
                    <div>
                      <label className="mb-1 block text-xs font-medium text-ink-700">
                        Source Organisation / Provider
                      </label>
                      <input
                        type="text"
                        required
                        value={evSourceOrg}
                        onChange={(e) => setEvSourceOrg(e.target.value)}
                        placeholder="e.g. Demo Telecom / Demo Bank"
                        className="w-full rounded-xl border border-[#DCE6E0] bg-forest-50 px-3 py-2 text-xs text-ink-900 outline-none focus:border-forest-700"
                      />
                    </div>
                    <div>
                      <label className="mb-1 block text-xs font-medium text-ink-700">
                        Source Reference No. (optional)
                      </label>
                      <input
                        type="text"
                        value={evSourceRef}
                        onChange={(e) => setEvSourceRef(e.target.value)}
                        className="w-full rounded-xl border border-[#DCE6E0] bg-forest-50 px-3 py-2 text-xs text-ink-900 outline-none focus:border-forest-700"
                      />
                    </div>
                    <div>
                      <label className="mb-1 block text-xs font-medium text-ink-700">
                        Date Received
                      </label>
                      <input
                        type="datetime-local"
                        required
                        value={evDateReceived}
                        onChange={(e) => setEvDateReceived(e.target.value)}
                        className="w-full rounded-xl border border-[#DCE6E0] bg-forest-50 px-3 py-2 text-xs text-ink-900 outline-none focus:border-forest-700"
                      />
                    </div>
                    <div>
                      <label className="mb-1 block text-xs font-medium text-ink-700">
                        Receiving Officer
                      </label>
                      <input
                        type="text"
                        required
                        value={evReceivingOfficer}
                        onChange={(e) => setEvReceivingOfficer(e.target.value)}
                        className="w-full rounded-xl border border-[#DCE6E0] bg-forest-50 px-3 py-2 text-xs text-ink-900 outline-none focus:border-forest-700"
                      />
                    </div>
                    <div className="sm:col-span-2">
                      <label className="mb-1 block text-xs font-medium text-ink-700">
                        Description
                      </label>
                      <textarea
                        required
                        minLength={5}
                        rows={2}
                        value={evDesc}
                        onChange={(e) => setEvDesc(e.target.value)}
                        className="w-full rounded-xl border border-[#DCE6E0] bg-forest-50 px-3 py-2 text-xs text-ink-900 outline-none focus:border-forest-700"
                      />
                    </div>
                    <div className="sm:col-span-2">
                      <button
                        type="submit"
                        disabled={uploading}
                        className="w-full rounded-xl bg-forest-700 py-2.5 text-xs font-semibold text-white hover:bg-forest-900 disabled:opacity-50"
                      >
                        {uploading ? "Hashing & Storing Original..." : "Upload & Register Evidence"}
                      </button>
                    </div>
                  </form>
                </div>
              </div>

              {/* Right Column: Assignments, Notes, Timeline */}
              <div className="space-y-6">
                <div className="rounded-2xl border border-[#DCE6E0] bg-white p-6 shadow-card">
                  <h3 className="mb-3 text-sm font-bold text-ink-900">Assigned Officers</h3>
                  <ul className="space-y-2 text-xs">
                    {caseData.assignments.map((a) => (
                      <li
                        key={a.id}
                        className="rounded-xl border border-[#DCE6E0] bg-forest-50 p-3 text-ink-700"
                      >
                        <div className="flex items-center justify-between">
                          <span className="font-semibold text-ink-900">{a.io_full_name}</span>
                          <span
                            className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                              a.is_active
                                ? "bg-forest-100 text-forest-700"
                                : "bg-slate-200 text-ink-500"
                            }`}
                          >
                            {a.is_active ? "ACTIVE" : "UNASSIGNED"}
                          </span>
                        </div>
                        <div className="text-[11px] text-ink-500">{a.io_email}</div>
                      </li>
                    ))}
                  </ul>
                </div>

                <div className="rounded-2xl border border-[#DCE6E0] bg-white p-6 shadow-card">
                  <h3 className="mb-3 flex items-center gap-2 text-sm font-bold text-ink-900">
                    <MessageSquare className="h-4 w-4 text-forest-700" />
                    Confidential Investigation Notes
                  </h3>
                  <div className="mb-3 max-h-48 space-y-2 overflow-y-auto">
                    {caseData.investigation_notes.length === 0 ? (
                      <p className="text-xs text-ink-500">No investigation notes yet.</p>
                    ) : (
                      caseData.investigation_notes.map((n) => (
                        <div
                          key={n.id}
                          className="rounded-xl border border-[#DCE6E0] bg-forest-50 p-3 text-xs"
                        >
                          <div className="text-[10px] font-semibold text-forest-700">
                            {n.author_name} {n.category ? `• ${n.category}` : ""}
                          </div>
                          <p className="mt-1 text-ink-900">{n.note_text}</p>
                        </div>
                      ))
                    )}
                  </div>
                  <form onSubmit={handleAddNote} className="space-y-2">
                    <input
                      type="text"
                      value={noteCategory}
                      onChange={(e) => setNoteCategory(e.target.value)}
                      placeholder="Category (optional)"
                      className="w-full rounded-xl border border-[#DCE6E0] bg-forest-50 px-3 py-2 text-xs text-ink-900 outline-none focus:border-forest-700"
                    />
                    <textarea
                      required
                      rows={2}
                      value={noteText}
                      onChange={(e) => setNoteText(e.target.value)}
                      placeholder="Add confidential case note..."
                      className="w-full rounded-xl border border-[#DCE6E0] bg-forest-50 px-3 py-2 text-xs text-ink-900 outline-none focus:border-forest-700"
                    />
                    <button
                      type="submit"
                      className="w-full rounded-xl border border-[#DCE6E0] bg-white py-2 text-xs font-semibold text-ink-900 hover:bg-forest-50"
                    >
                      Save Investigation Note
                    </button>
                  </form>
                </div>

                <div className="rounded-2xl border border-[#DCE6E0] bg-white p-6 shadow-card">
                  <h3 className="mb-3 text-sm font-bold text-ink-900">Case Activity Timeline</h3>
                  <ul className="space-y-2 text-xs">
                    {caseData.status_history.length === 0 ? (
                      <li className="text-ink-500">Case opened.</li>
                    ) : (
                      caseData.status_history.map((h) => (
                        <li
                          key={h.id}
                          className="rounded-xl border border-[#DCE6E0] bg-forest-50 p-2.5"
                        >
                          <span className="font-semibold text-forest-700">{h.to_status}</span>
                          {h.reason && <span className="text-ink-700"> — {h.reason}</span>}
                          <div className="mt-0.5 text-[10px] text-ink-500">
                            {new Date(h.created_at).toLocaleString()}
                          </div>
                        </li>
                      ))
                    )}
                  </ul>
                </div>
              </div>
            </div>
          </>
        )}
      </div>
    </PortalLayout>
  );
}
