import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { AlertTriangle, ArrowRight, BrainCircuit, CheckCircle2, CircleHelp, Network, RefreshCw, ShieldCheck } from "lucide-react";
import { apiRequest, BehaviourShiftData, CaseListItem, CaseListResponse, FlowSageSuggestionsData, GapPredictorData, LeadRankingSuggestionsData, MoFingerprintSuggestionsData, ScamTypologyResultsData, TamilNameTwinsData } from "../api/client";
import { ErrorAlert, PageHeader } from "../components/UiPrimitives";
import { PortalLayout } from "../layouts/PortalLayout";

type ModuleKey = "m1" | "m2" | "m3" | "m4" | "m5" | "m6" | "m7";
type ModuleResult = { status: "idle" | "loading" | "completed" | "unavailable"; count?: number; note?: string };
const modules: { key: ModuleKey; name: string; purpose: string; label: string }[] = [
  { key: "m1", name: "GraphSAGE Lookalike Lens", purpose: "Surfaces graph-based entity and relationship leads for investigator review.", label: "M1" },
  { key: "m2", name: "Advanced Lead Ranker", purpose: "Prioritizes candidate leads with feature-level explanations and provenance.", label: "M2" },
  { key: "m3", name: "Behaviour Shift", purpose: "Highlights unusual changes in observed activity patterns over time.", label: "M3" },
  { key: "m4", name: "Gap Predictor", purpose: "Identifies incomplete evidence coverage and possible investigative gaps.", label: "M4" },
  { key: "m5", name: "Tamil Name Twin", purpose: "Finds unverified name similarity candidates, including transliteration patterns.", label: "M5" },
  { key: "m6", name: "Scam Typology Router", purpose: "Routes observed indicators to possible scam typologies for review.", label: "M6" },
  { key: "m7", name: "MO Fingerprint", purpose: "Compares case patterns using evidence-backed operational indicators.", label: "M7" },
];

function resultCount(key: ModuleKey, value: unknown): number {
  const data = value as Record<string, unknown>;
  if (key === "m1") return Array.isArray(data.leads) ? data.leads.length : 0;
  if (key === "m2") return Array.isArray(data.suggestions) ? data.suggestions.length : 0;
  if (key === "m3") return Array.isArray(data.suggestions) ? data.suggestions.length : 0;
  if (key === "m4") return Array.isArray(data.suggestions) ? data.suggestions.length : 0;
  if (key === "m5") return Array.isArray(data.candidates) ? data.candidates.length : 0;
  if (key === "m6") return Array.isArray(data.suggestions) ? data.suggestions.length : 0;
  return Array.isArray(data.candidates) ? data.candidates.length : 0;
}

function available(key: ModuleKey, value: unknown): boolean {
  if (key === "m1" || key === "m2" || key === "m5" || key === "m6") return (value as { available?: boolean }).available !== false;
  return true;
}

const endpointFor = (id: string, key: ModuleKey): string => {
  const prefix = `/police/cases/${id}/intelligence/`;
  return ({
    m1: `${prefix}flow-suggestions?top_k=20`,
    m2: `${prefix}lead-ranking-suggestions?top_k=20`,
    m3: `${prefix}behaviour-shift`,
    m4: `${prefix}gap-predictor`,
    m5: `${prefix}tamil-name-twins?top_k=30`,
    m6: `${prefix}scam-typologies?top_k=8`,
    m7: `${prefix}mo-fingerprint-suggestions?top_k=10&minimum_score=20`,
  } as Record<ModuleKey, string>)[key];
};

export function PoliceIntelligenceCentrePage() {
  const [cases, setCases] = useState<CaseListItem[]>([]);
  const [caseId, setCaseId] = useState("");
  const [casesLoading, setCasesLoading] = useState(true);
  const [caseError, setCaseError] = useState<string | null>(null);
  const [results, setResults] = useState<Record<ModuleKey, ModuleResult>>({ m1: { status: "idle" }, m2: { status: "idle" }, m3: { status: "idle" }, m4: { status: "idle" }, m5: { status: "idle" }, m6: { status: "idle" }, m7: { status: "idle" } });
  const [runId, setRunId] = useState(0);
  useEffect(() => {
    let active = true;
    apiRequest<CaseListResponse>("/police/cases?page=1&page_size=100&sort_order=desc")
      .then((data) => { if (active) { setCases(data.items); setCaseId(data.items[0]?.id ?? ""); } })
      .catch((error: unknown) => { if (active) setCaseError(error instanceof Error ? error.message : "Authorized cases could not be loaded."); })
      .finally(() => { if (active) setCasesLoading(false); });
    return () => { active = false; };
  }, []);
  useEffect(() => {
    if (!caseId) return;
    let active = true;
    const keys = modules.map((item) => item.key);
    setResults(Object.fromEntries(keys.map((key) => [key, { status: "loading" }])) as Record<ModuleKey, ModuleResult>);
    Promise.all(keys.map(async (key) => {
      try {
        const data = await apiRequest<FlowSageSuggestionsData | LeadRankingSuggestionsData | BehaviourShiftData | GapPredictorData | TamilNameTwinsData | ScamTypologyResultsData | MoFingerprintSuggestionsData>(endpointFor(caseId, key));
        const isAvailable = available(key, data);
        return [key, { status: isAvailable ? "completed" : "unavailable", count: resultCount(key, data), note: !isAvailable ? (data as { message?: string | null }).message ?? "Required model or artifact is unavailable." : undefined }] as const;
      } catch (error) {
        return [key, { status: "unavailable", note: error instanceof Error ? error.message : "This module could not return a result." }] as const;
      }
    })).then((entries) => { if (active) setResults(Object.fromEntries(entries) as Record<ModuleKey, ModuleResult>); });
    return () => { active = false; };
  }, [caseId, runId]);
  const selectedCase = cases.find((item) => item.id === caseId);
  const doneCount = useMemo(() => Object.values(results).filter((item) => item.status === "completed").length, [results]);

  return <PortalLayout portalTitle="Neural Intelligence Centre" portalSubtitle="Case-scoped advisory analysis · Investigator-controlled review">
    <div className="page-enter space-y-6">
      <PageHeader title="Neural Intelligence Centre" description="Review outputs from seven case-scoped modules. Results remain advisory and preserve their source provenance in the investigation workspace." actions={<div className="flex items-center gap-2"><label htmlFor="intelligence-case" className="sr-only">Select assigned case</label><select id="intelligence-case" value={caseId} onChange={(event) => setCaseId(event.target.value)} disabled={casesLoading || !cases.length} className="max-w-[min(70vw,24rem)] rounded-xl border border-[#DCE3EC] bg-white px-3 py-2.5 text-xs font-semibold text-ink-900">{casesLoading && <option value="">Loading assigned cases…</option>}{!casesLoading && !cases.length && <option value="">No assigned cases</option>}{cases.map((item) => <option value={item.id} key={item.id}>{item.case_number} · {item.title}</option>)}</select><button type="button" disabled={!caseId || Object.values(results).some((result) => result.status === "loading")} onClick={() => setRunId((value) => value + 1)} aria-label="Refresh module results" className="rounded-xl border border-[#DCE3EC] bg-white p-2.5 text-ink-700 hover:border-forest-500 disabled:opacity-50"><RefreshCw className="h-4 w-4"/></button></div>} />
      {caseError && <ErrorAlert message={caseError} />}
      {selectedCase && <section className="surface-card flex flex-wrap items-center justify-between gap-4 border-l-4 border-l-[#C69A35] p-4 sm:px-5"><div><div className="text-[10px] font-bold uppercase tracking-[.15em] text-ink-500">Selected authorized case</div><div className="mt-1 text-sm font-bold text-ink-900">{selectedCase.case_number} · {selectedCase.title}</div><div className="mt-1 text-xs text-ink-500">{selectedCase.category} · {selectedCase.district} · {selectedCase.status.replace(/_/g, " ")}</div></div><Link to={`/police/cases/${caseId}/intelligence`} className="inline-flex items-center gap-2 rounded-lg border border-[#DCE3EC] px-3 py-2 text-xs font-semibold text-forest-700 hover:border-forest-500">Open investigation intelligence <ArrowRight className="h-3.5 w-3.5"/></Link></section>}
      <section className="relative overflow-hidden rounded-2xl bg-forest-950 p-5 text-white sm:p-7"><div className="absolute -right-10 -top-16 h-56 w-56 rounded-full border border-white/10"/><div className="absolute -right-2 -top-8 h-40 w-40 rounded-full border border-[#C69A35]/20"/><div className="relative grid gap-6 md:grid-cols-[1fr_auto] md:items-center"><div><div className="flex items-center gap-2 text-[#E1BB62]"><BrainCircuit className="h-4 w-4"/><span className="text-[10px] font-bold uppercase tracking-[.18em]">Investigation intelligence</span></div><h2 className="mt-3 text-xl font-bold tracking-tight sm:text-2xl">Seven analytical lenses. One investigator-led workflow.</h2><p className="mt-2 max-w-2xl text-xs leading-relaxed text-slate-300">The centre requests each module against the selected case through existing case-authorized APIs. Availability and result counts reflect those responses; they are not live-system activity indicators.</p></div><div className="flex items-center gap-3 rounded-xl border border-white/10 bg-white/5 p-4"><div className="grid h-10 w-10 place-items-center rounded-xl bg-[#C69A35]/15 text-[#E1BB62]"><Network className="h-5 w-5"/></div><div><div className="text-xl font-bold">{selectedCase ? `${doneCount}/7` : "—"}</div><div className="text-[10px] text-slate-300">modules returned</div></div></div></div></section>
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">{modules.map((item, index) => {
        const result = results[item.key];
        const statusText = result.status === "loading" ? "Requesting result" : result.status === "completed" ? "Completed" : result.status === "unavailable" ? "Unavailable" : "Select a case";
        const color = result.status === "completed" ? "text-[#168568] bg-[#E7F4EF]" : result.status === "loading" ? "text-[#496884] bg-[#EEF3F8]" : result.status === "unavailable" ? "text-[#9A6A14] bg-[#FBF4E5]" : "text-ink-500 bg-forest-50";
        const Icon = result.status === "completed" ? CheckCircle2 : result.status === "unavailable" ? CircleHelp : result.status === "loading" ? RefreshCw : BrainCircuit;
        return <article key={item.key} className="surface-card group relative overflow-hidden p-5 transition duration-200 hover:-translate-y-0.5 hover:border-[#C69A35]/60 hover:shadow-lg"><div className="flex items-start justify-between gap-3"><div className="flex items-center gap-3"><div className="grid h-10 w-10 place-items-center rounded-xl bg-forest-50 text-forest-700"><span className="text-[10px] font-bold tracking-wide">{item.label}</span></div><div><h3 className="text-sm font-bold text-ink-900">{item.name}</h3><div className={`mt-1 inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[9px] font-semibold ${color}`}><Icon className={`h-3 w-3 ${result.status === "loading" ? "animate-spin" : ""}`}/>{statusText}</div></div></div><span className="text-[10px] font-semibold tabular-nums text-ink-400">0{index + 1}</span></div><p className="mt-4 min-h-10 text-xs leading-relaxed text-ink-500">{item.purpose}</p><div className="mt-4 flex items-center justify-between border-t border-[#E8EDF3] pt-3"><span className="text-[10px] text-ink-500">{result.status === "completed" ? `${result.count ?? 0} returned suggestion${result.count === 1 ? "" : "s"}` : result.status === "loading" ? "Waiting for authorized API response…" : result.note ? "See status detail" : "No case result loaded"}</span>{caseId && <Link to={`/police/cases/${caseId}/intelligence`} className="inline-flex items-center gap-1 text-[10px] font-semibold text-forest-700 hover:text-forest-950">Open workspace <ArrowRight className="h-3 w-3"/></Link>}</div>{result.note && <p className="mt-2 text-[10px] leading-relaxed text-ink-500">{result.note}</p>}</article>;
      })}</div>
      <div className="grid gap-4 md:grid-cols-2"><div className="surface-card flex gap-3 p-4"><ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-[#168568]"/><p className="text-[11px] leading-relaxed text-ink-500"><strong className="text-ink-900">Advisory outputs.</strong> Similarity, ranking, and pattern results are suggestions for investigator review; they do not confirm identity, evidence, criminal involvement, or guilt.</p></div><div className="surface-card flex gap-3 p-4"><AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-[#C69A35]"/><p className="text-[11px] leading-relaxed text-ink-500"><strong className="text-ink-900">Interpret with context.</strong> A zero result count can mean the module returned no suggestions for this case. Unavailable means the request or required model was not available; it is not an investigative finding.</p></div></div>
    </div>
  </PortalLayout>;
}
