import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { Activity, ArrowRight, BrainCircuit, BriefcaseBusiness, ClipboardList, FileText, ShieldAlert } from "lucide-react";
import { apiRequest, CaseDashboardData } from "../api/client";
import { useAuth } from "../auth/AuthContext";
import { EmptyState, ErrorAlert, PageHeader, StatCard } from "../components/UiPrimitives";
import { PortalLayout } from "../layouts/PortalLayout";

interface PoliceDashboardPayload {
  officer_id: string;
  full_name: string;
  role: string;
  assigned_cases_count: number;
  pending_queue_count: number;
  pending_queue_access: boolean;
}

const STATUS_COLORS: Record<string, string> = {
  OPEN: "#496884", UNDER_INVESTIGATION: "#C69A35", EVIDENCE_COLLECTION: "#168568",
  ANALYSIS_PENDING: "#8469A8", ON_HOLD: "#D69A2D", CLOSED: "#A7B1BE",
};

function CaseDistribution({ data }: { data: CaseDashboardData }) {
  const statusLabels: Record<string, string> = { OPEN: "Open", UNDER_INVESTIGATION: "Investigating", EVIDENCE_COLLECTION: "Evidence collection", ANALYSIS_PENDING: "Analysis pending", ON_HOLD: "On hold", CLOSED: "Closed" };
  const statusCounts = data.recent_cases.reduce<Record<string, number>>((counts, item) => {
    counts[item.status] = (counts[item.status] ?? 0) + 1;
    return counts;
  }, {});
  const values = Object.entries(statusLabels).map(([status, label]) => [label, statusCounts[status] ?? 0, STATUS_COLORS[status]] as const).filter(([, count]) => count > 0);
  const total = values.reduce((sum, entry) => sum + entry[1], 0);
  let cursor = 0;
  const gradient = total ? values.map(([, count, color]) => {
    const start = cursor; cursor += (count / total) * 100;
    return `${color} ${start}% ${cursor}%`;
  }).join(", ") : "#e7ebf1 0% 100%";
  return (
    <section className="surface-card p-5 sm:p-6">
      <div className="flex items-start justify-between gap-4">
        <div><h2 className="text-sm font-bold text-ink-900">Recent case status</h2><p className="mt-1 text-xs text-ink-500">Status distribution for case records returned by the dashboard</p></div>
        <BriefcaseBusiness className="h-4 w-4 text-forest-700" />
      </div>
      {total ? <div className="mt-6 flex flex-col items-center gap-6 sm:flex-row sm:justify-around">
        <div className="relative h-40 w-40 shrink-0 rounded-full" style={{ background: `conic-gradient(${gradient})` }} role="img" aria-label={`Case distribution across ${total} cases`}>
          <div className="absolute inset-[19px] flex flex-col items-center justify-center rounded-full bg-white"><strong className="text-3xl text-ink-900">{total}</strong><span className="text-[10px] uppercase tracking-wider text-ink-500">records</span></div>
        </div>
        <ul className="grid w-full gap-3 sm:w-auto">{values.map(([label, count, color]) => <li key={label} className="flex items-center justify-between gap-8 text-xs"><span className="flex items-center gap-2 text-ink-700"><i className="h-2.5 w-2.5 rounded-full" style={{ background: color }} />{label}</span><strong className="text-ink-900">{count}</strong></li>)}</ul>
      </div> : <div className="mt-5 rounded-xl bg-forest-50 p-6 text-center text-xs text-ink-500">No recent case records are available to show a status distribution.</div>}
    </section>
  );
}

function ActivityTimeline({ data }: { data: CaseDashboardData }) {
  const points = useMemo(() => {
    const now = new Date();
    const months = Array.from({ length: 6 }, (_, index) => {
      const date = new Date(now.getFullYear(), now.getMonth() - (5 - index), 1);
      return { key: `${date.getFullYear()}-${date.getMonth()}`, label: date.toLocaleDateString(undefined, { month: "short" }), value: 0 };
    });
    for (const item of data.recent_cases) {
      const date = new Date(item.created_at);
      if (Number.isNaN(date.getTime())) continue;
      const key = `${date.getFullYear()}-${date.getMonth()}`;
      const month = months.find((point) => point.key === key);
      if (month) month.value += 1;
    }
    return months;
  }, [data.recent_cases]);
  const max = Math.max(1, ...points.map((point) => point.value));
  const coords = points.map((point, index) => `${28 + index * 66},${120 - (point.value / max) * 84}`).join(" ");
  return <section className="surface-card p-5 sm:p-6">
    <div className="flex items-start justify-between"><div><h2 className="text-sm font-bold text-ink-900">Case activity</h2><p className="mt-1 text-xs text-ink-500">Creation trend for cases returned in recent activity</p></div><Activity className="h-4 w-4 text-forest-700" /></div>
    {data.recent_cases.length ? <div className="mt-5"><svg viewBox="0 0 390 150" className="h-40 w-full overflow-visible" role="img" aria-label="Monthly case creation trend based on recent cases"><line x1="20" y1="120" x2="372" y2="120" stroke="#dce3ec"/><polyline points={coords} fill="none" stroke="#496884" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" />{points.map((point, index) => { const x = 28 + index * 66; const y = 120 - (point.value / max) * 84; return <g key={point.key}><circle cx={x} cy={y} r="4" fill="#C69A35" stroke="white" strokeWidth="2"/><text x={x} y="143" textAnchor="middle" fontSize="10" fill="#66758A">{point.label}</text></g>; })}</svg><p className="mt-1 text-[10px] text-ink-500">Based on {data.recent_cases.length} recent case records supplied by the case dashboard.</p></div> : <div className="mt-5 rounded-xl bg-forest-50 p-6 text-center text-xs text-ink-500">Activity history is unavailable.</div>}
  </section>;
}

export function PoliceDashboard() {
  const { user } = useAuth();
  const [profile, setProfile] = useState<PoliceDashboardPayload | null>(null);
  const [cases, setCases] = useState<CaseDashboardData | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  useEffect(() => {
    let active = true;
    Promise.all([apiRequest<PoliceDashboardPayload>("/police/dashboard"), apiRequest<CaseDashboardData>("/police/cases/dashboard")])
      .then(([officer, dashboard]) => { if (active) { setProfile(officer); setCases(dashboard); } })
      .catch((cause: unknown) => { if (active) setError(cause instanceof Error ? cause.message : "Dashboard data could not be loaded."); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, []);

  const recent = cases?.recent_cases ?? [];
  return <PortalLayout portalTitle="Investigation Workbench" portalSubtitle="Operational overview · Investigator workspace">
    <div className="page-enter space-y-6">
      <PageHeader title={`Good day, ${profile?.full_name ?? user?.full_name ?? "Officer"}`} description="Your assigned investigations, review workload, and recent case activity." actions={<><Link to="/police/cases" className="inline-flex items-center gap-2 rounded-xl bg-forest-950 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-forest-800"><BriefcaseBusiness className="h-4 w-4"/>Open investigations<ArrowRight className="h-4 w-4"/></Link><Link to="/police/queue" className="inline-flex items-center gap-2 rounded-xl border border-[#DCE3EC] bg-white px-4 py-2.5 text-sm font-semibold text-ink-900 transition hover:border-forest-500"><ClipboardList className="h-4 w-4 text-forest-700"/>Review queue</Link></>} />
      {error && <ErrorAlert message={error} />}
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard label="Assigned investigations" value={cases?.total_assigned ?? (loading ? "—" : profile?.assigned_cases_count ?? "—")} hint="Cases within your authorization scope" accent="forest" />
        <StatCard label="Pending review" value={profile?.pending_queue_access ? profile.pending_queue_count : "—"} hint={profile?.pending_queue_access ? "Complaints awaiting officer review" : "Queue access is not available"} accent={(profile?.pending_queue_count ?? 0) > 0 ? "amber" : "default"} />
        <StatCard label="Require attention" value={cases?.requiring_attention ?? (loading ? "—" : "Unavailable")} hint="Assigned cases flagged by the case dashboard" accent={(cases?.requiring_attention ?? 0) > 0 ? "amber" : "default"} />
        <StatCard label="Officer access" value={profile?.role ?? user?.role ?? "IO"} hint="Role-based case access enforced" />
      </div>
      <div className="grid gap-5 xl:grid-cols-2">{cases ? <CaseDistribution data={cases} /> : <section className="surface-card p-6"><h2 className="text-sm font-bold">Case distribution</h2><p className="mt-3 text-xs text-ink-500">{loading ? "Loading authorized case summary…" : "Case distribution is unavailable."}</p></section>}{cases ? <ActivityTimeline data={cases} /> : <section className="surface-card p-6"><h2 className="text-sm font-bold">Case activity</h2><p className="mt-3 text-xs text-ink-500">{loading ? "Loading activity…" : "Activity history is unavailable."}</p></section>}</div>
      <div className="grid gap-5 xl:grid-cols-[1.35fr_.85fr]">
        <section className="surface-card overflow-hidden"><div className="flex items-center justify-between border-b border-[#E8EDF3] px-5 py-4"><div><h2 className="text-sm font-bold text-ink-900">Recent investigations</h2><p className="mt-1 text-xs text-ink-500">Most recent cases available to your account</p></div><Link to="/police/cases" className="text-xs font-semibold text-forest-700 hover:text-forest-950">All cases <ArrowRight className="ml-1 inline h-3.5 w-3.5"/></Link></div>
          {recent.length ? <div className="divide-y divide-[#E8EDF3]">{recent.slice(0, 5).map((item) => <Link key={item.id} to={`/police/cases/${item.id}`} className="flex items-center justify-between gap-4 px-5 py-3.5 transition hover:bg-forest-50"><div className="min-w-0"><div className="truncate text-xs font-semibold text-ink-900">{item.case_number} <span className="font-normal text-ink-500">· {item.title}</span></div><div className="mt-1 text-[11px] text-ink-500">{item.category} · {item.district}</div></div><span className="shrink-0 rounded-full bg-forest-100 px-2.5 py-1 text-[10px] font-semibold text-forest-700">{item.status.replace(/_/g, " ")}</span></Link>)}</div> : <div className="p-4"><EmptyState title={loading ? "Loading investigations" : "No recent investigations"} description={loading ? "Fetching cases available to your account." : "Assigned cases will appear here when available."} /></div>}</section>
        <section className="surface-card p-5"><div className="flex items-start gap-3"><div className="rounded-xl bg-[#F5F0E3] p-2.5 text-[#8A6720]"><ShieldAlert className="h-4 w-4"/></div><div><h2 className="text-sm font-bold text-ink-900">Next actions</h2><p className="mt-1 text-xs text-ink-500">Investigator-controlled workflows</p></div></div><div className="mt-4 space-y-2"><Link to="/police/queue" className="flex items-center justify-between rounded-xl border border-[#E8EDF3] p-3 text-xs font-semibold text-ink-900 hover:border-forest-500"><span className="flex items-center gap-2"><ClipboardList className="h-4 w-4 text-forest-700"/>Review complaint queue</span><ArrowRight className="h-4 w-4 text-ink-400"/></Link><Link to="/police/cases" className="flex items-center justify-between rounded-xl border border-[#E8EDF3] p-3 text-xs font-semibold text-ink-900 hover:border-forest-500"><span className="flex items-center gap-2"><BriefcaseBusiness className="h-4 w-4 text-forest-700"/>Open assigned case</span><ArrowRight className="h-4 w-4 text-ink-400"/></Link><Link to="/police/intelligence-centre" className="flex items-center justify-between rounded-xl border border-[#E8EDF3] p-3 text-xs font-semibold text-ink-900 hover:border-forest-500"><span className="flex items-center gap-2"><BrainCircuit className="h-4 w-4 text-forest-700"/>Review neural intelligence</span><ArrowRight className="h-4 w-4 text-ink-400"/></Link><Link to="/police/cases" className="flex items-center justify-between rounded-xl border border-[#E8EDF3] p-3 text-xs font-semibold text-ink-900 hover:border-forest-500"><span className="flex items-center gap-2"><FileText className="h-4 w-4 text-forest-700"/>Generate case reports</span><ArrowRight className="h-4 w-4 text-ink-400"/></Link></div><div className="mt-4 rounded-xl bg-forest-50 p-3 text-[11px] leading-relaxed text-ink-500"><strong className="text-ink-700">Advisory safeguard:</strong> model outputs support review and do not establish identity, criminal involvement, or guilt.</div></section>
      </div>
    </div>
  </PortalLayout>;
}
