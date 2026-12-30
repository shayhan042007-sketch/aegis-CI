import { useCallback, useEffect, useState } from "react";
import { Activity, AlertTriangle, CheckCircle2 } from "lucide-react";
import { ApiError, apiRequest } from "../api/client";
import { ErrorAlert, PageHeader, StatCard } from "../components/UiPrimitives";
import { PortalLayout } from "../layouts/PortalLayout";

interface MonitorModel { name: string; status: string; integrity_status: string; model_version: string | null; artifact_sha256: string | null; feature_schema_version: string | null; detail: string | null; training_metadata?: Record<string, unknown> | null }
interface Metric { successes: number; failures: number; unavailable_events: number; latency_p50_ms: number | null; latency_p95_ms: number | null; mean_candidate_count: number | null; agreement: number; disagreement: number; single_model: number; drift: { status: string; threshold: number; max_psi: number | null; drifted_features: { feature: string; psi: number }[] } | null }
interface Snapshot { registry: MonitorModel[]; inference: Record<string, Metric>; dispositions: { count: number; counts: Record<string, number>; proportions: Record<string, number>; interpretation: string }; metrics_scope: string }
const fmt = (value: number | null) => value == null ? "Unavailable" : value.toFixed(1);

export function AdminIntelligenceMonitoringPage() {
  const [snapshot, setSnapshot] = useState<Snapshot | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const load = useCallback(async () => {
    setLoading(true);
    try { setSnapshot(await apiRequest<Snapshot>("/admin/intelligence-monitoring")); setError(null); }
    catch (cause) { setError(cause instanceof ApiError ? cause.message : "Could not load intelligence monitoring."); }
    finally { setLoading(false); }
  }, []);
  useEffect(() => { void load(); }, [load]);
  return <PortalLayout portalTitle="Intelligence Monitoring" portalSubtitle="Administrator only · Read-only aggregate monitoring">
    <div className="space-y-6">
      <PageHeader title="Intelligence Quality and Model Monitoring" description="Artifact health, process-local inference metrics, feature drift and aggregate investigator assessments. No case identifiers or evidence details are shown." actions={<button onClick={() => void load()} className="rounded-lg border px-3 py-2 text-xs font-semibold">Refresh</button>} />
      {error && <ErrorAlert message={error} />}
      {loading && !snapshot && <div className="rounded-xl border bg-white p-6 text-sm text-ink-500">Loading monitoring data…</div>}
      {!loading && !error && !snapshot && <div className="rounded-xl border bg-white p-6 text-sm text-ink-500">Monitoring data is unavailable.</div>}
      {snapshot && <>
        <section className="grid gap-4 md:grid-cols-3">{snapshot.registry.map((model) => <article key={model.name} className="rounded-2xl border border-[#DCE6E0] bg-white p-5 shadow-card">
          <div className="flex items-center justify-between"><h2 className="font-bold capitalize">{model.name.replace(/_/g, " ")}</h2>{model.status === "available" ? <CheckCircle2 className="h-5 w-5 text-forest-700" /> : <AlertTriangle className="h-5 w-5 text-amber-700" />}</div>
          <p className="mt-2 text-sm">Status: <strong className="uppercase">{model.status}</strong></p><p className="mt-1 text-xs text-ink-500">{model.detail ?? "Artifact validated and compatible."}</p>
          <dl className="mt-4 space-y-2 break-all text-xs"><div>Version: {model.model_version ?? "Unavailable"}</div><div>Feature schema: {model.feature_schema_version ?? "Unavailable"}</div><div>Artifact integrity: {model.integrity_status.replace(/_/g, " ")}</div><div>Artifact SHA-256: {model.artifact_sha256 ?? "Unavailable"}</div></dl>
          {model.training_metadata && <details className="mt-3 text-xs"><summary className="cursor-pointer font-semibold">Training metadata</summary><pre className="mt-2 overflow-auto rounded bg-forest-50 p-2">{JSON.stringify(model.training_metadata, null, 2)}</pre></details>}
        </article>)}</section>
        <section className="grid gap-4 lg:grid-cols-3">{Object.entries(snapshot.inference).map(([name, metric]) => <article key={name} className="rounded-2xl border border-[#DCE6E0] bg-white p-5 shadow-card">
          <h2 className="mb-3 flex items-center gap-2 font-bold capitalize"><Activity className="h-4 w-4" />{name.replace(/_/g, " ")} inference</h2>
          <div className="grid grid-cols-2 gap-3 text-xs"><div>Successes <b>{metric.successes}</b></div><div>Failures <b>{metric.failures}</b></div><div>Unavailable <b>{metric.unavailable_events}</b></div><div>Mean candidates <b>{fmt(metric.mean_candidate_count)}</b></div><div>Latency p50 <b>{fmt(metric.latency_p50_ms)} ms</b></div><div>Latency p95 <b>{fmt(metric.latency_p95_ms)} ms</b></div><div>Agreement <b>{metric.agreement}</b></div><div>Disagreement <b>{metric.disagreement}</b></div><div>Single model <b>{metric.single_model}</b></div></div>
          <div className="mt-4 rounded-lg bg-forest-50 p-3 text-xs"><b>Feature drift:</b> {metric.drift?.status.replace(/_/g, " ") ?? "No current feature sample"}{metric.drift?.max_psi != null && <span> · max PSI {metric.drift.max_psi.toFixed(3)} (threshold {metric.drift.threshold})</span>}{!!metric.drift?.drifted_features.length && <ul className="mt-2 list-disc pl-4">{metric.drift.drifted_features.map((feature) => <li key={feature.feature}>{feature.feature}: PSI {feature.psi.toFixed(3)}</li>)}</ul>}</div>
        </article>)}</section>
        <section className="rounded-2xl border border-[#DCE6E0] bg-white p-5 shadow-card"><h2 className="font-bold">Investigator disposition statistics</h2><p className="mt-1 text-xs text-ink-500">{snapshot.dispositions.interpretation}</p><div className="mt-4 grid gap-3 sm:grid-cols-5"><StatCard label="Total assessments" value={snapshot.dispositions.count} />{Object.entries(snapshot.dispositions.counts).map(([key, count]) => <StatCard key={key} label={key.replace(/_/g, " ")} value={`${count} · ${((snapshot.dispositions.proportions[key] ?? 0) * 100).toFixed(1)}%`} />)}</div></section>
        <p className="text-xs text-ink-500">{snapshot.metrics_scope} Feature drift indicates a distribution change only; without verified outcome labels, it does not establish model performance degradation. Investigator dispositions are not ground truth.</p>
      </>}
    </div>
  </PortalLayout>;
}
