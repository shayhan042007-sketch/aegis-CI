import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { apiRequest } from "../api/client";

type ModuleResult = { key:string; name:string; endpoint:string; raw:Record<string,unknown>|null; error:string|null };
const MODULES = [
  {key:"M1",name:"GraphSAGE Lookalike Lens",endpoint:"flow-suggestions"},
  {key:"M2",name:"Lead Ranker",endpoint:"lead-ranking-suggestions"},
  {key:"M3",name:"Behaviour Shift",endpoint:"behaviour-shift"},
  {key:"M4",name:"Gap Predictor",endpoint:"gap-predictor"},
  {key:"M5",name:"Tamil Name Twin",endpoint:"tamil-name-twins"},
  {key:"M6",name:"Scam Typology Router",endpoint:"scam-typologies"},
  {key:"M7",name:"MO Fingerprint",endpoint:"mo-fingerprint-suggestions"},
];

function evidenceIds(value:unknown, output=new Set<string>(), key=""):Set<string>{
  if(Array.isArray(value)){if(key.toLowerCase().includes("evidence")&&value.every((item)=>typeof item==="string")){value.forEach((item)=>output.add(item));}else value.forEach((item)=>evidenceIds(item,output,key));}
  else if(value&&typeof value==="object") Object.entries(value as Record<string,unknown>).forEach(([childKey,child])=>evidenceIds(child,output,childKey));
  return output;
}
function candidatePairs(raw:Record<string,unknown>|null):Set<string>{
  const list=(raw?.leads??raw?.suggestions) as Record<string,unknown>[]|undefined;
  if(!Array.isArray(list))return new Set();
  return new Set(list.map((lead)=>{const source=lead.source as Record<string,unknown>|undefined;const target=lead.target as Record<string,unknown>|undefined;return source&&target?[String(source.node_id??source.node_ref??""),String(target.node_id??target.node_ref??"")].sort().join("::"):"";}).filter(Boolean));
}
function versionText(raw:Record<string,unknown>|null){if(!raw)return "Unavailable";return [raw.model_version,raw.matcher_version,raw.fingerprint_version,raw.similarity_version,raw.feature_schema_version,raw.taxonomy_version].filter((v)=>typeof v==="string"&&v).join(" · ")||"Version not reported by module";}
function matchingValues(value:unknown, matcher:RegExp, found:string[]=[]):string[]{
  if(Array.isArray(value)){value.forEach((item)=>matchingValues(item,matcher,found));}
  else if(value&&typeof value==="object") Object.entries(value as Record<string,unknown>).forEach(([key,child])=>{
    if(matcher.test(key)) found.push(typeof child==="string"?child:JSON.stringify(child));
    else matchingValues(child,matcher,found);
  });
  return [...new Set(found)].slice(0,12);
}

export function AIExplanationComparison({caseId}:{caseId:string}){
  const [modules,setModules]=useState<ModuleResult[]>(MODULES.map((item)=>({...item,raw:null,error:null})));
  const [loading,setLoading]=useState(true);
  const [reload,setReload]=useState(0);
  useEffect(()=>{
    let active=true;setLoading(true);
    Promise.all(MODULES.map(async (module):Promise<ModuleResult>=>{
      try {const raw=await apiRequest<Record<string,unknown>>(`/police/cases/${caseId}/intelligence/${module.endpoint}`);return {...module,raw,error:null};}
      catch(error){return {...module,raw:null,error:error instanceof Error?error.message:"Module output unavailable."};}
    })).then((results)=>{if(active)setModules(results);}).finally(()=>{if(active)setLoading(false);});
    return ()=>{active=false;};
  },[caseId,reload]);
  const pairComparison=useMemo(()=>{const m1=candidatePairs(modules.find((item)=>item.key==="M1")?.raw??null);const m2=candidatePairs(modules.find((item)=>item.key==="M2")?.raw??null);return {shared:[...m1].filter((pair)=>m2.has(pair)),m1Only:[...m1].filter((pair)=>!m2.has(pair)),m2Only:[...m2].filter((pair)=>!m1.has(pair))};},[modules]);
  return <section className="space-y-4" aria-labelledby="comparison-title">
    <div className="rounded-2xl border border-[#DCE6E0] bg-white p-5 shadow-card"><div className="flex flex-wrap items-center justify-between gap-3"><div><h2 id="comparison-title" className="text-base font-bold">AI explanation comparison</h2><p className="mt-1 text-xs text-ink-600">Outputs are shown as recorded or returned by M1–M7. Scores have different meanings and are not combined.</p></div><button type="button" onClick={()=>setReload((value)=>value+1)} className="rounded-lg border px-3 py-2 text-xs font-semibold">Refresh module outputs</button></div>
      {loading?<p className="mt-4 text-xs text-ink-500">Loading case-authorized module outputs…</p>:null}
      {!loading&&(pairComparison.shared.length+pairComparison.m1Only.length+pairComparison.m2Only.length>0)&&<div className="mt-4 rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs"><b>M1/M2 candidate comparison:</b> {pairComparison.shared.length} source/target pair(s) appear in both sets, {pairComparison.m1Only.length} only in M1, and {pairComparison.m2Only.length} only in M2. This compares candidate references only; model agreement is not evidence or proof.</div>}
      {!loading&&modules.every((item)=>item.error||item.raw?.available===false)&&<p className="mt-4 text-xs text-ink-500">No module outputs are currently available for this case.</p>}
    </div>
    <div className="grid gap-4 lg:grid-cols-2">{modules.map((module)=>{
      const raw=module.raw;const ids=[...evidenceIds(raw)];const unavailable=!!module.error||!raw||raw.available===false;
      const supporting=matchingValues(raw,/support|indicator|feature_contribution/i);
      const contradictory=matchingValues(raw,/contradict|counter_evidence/i);
      const missing=matchingValues(raw,/missing|gap/i);
      const scores=matchingValues(raw,/^(score|confidence|similarity_score|rank_score)$/i);
      return <article key={module.key} className="rounded-2xl border border-[#DCE6E0] bg-white p-4 shadow-card"><div className="flex items-start justify-between gap-3"><div><p className="text-[10px] font-bold uppercase tracking-wider text-[#8A6720]">{module.key}</p><h3 className="text-sm font-bold">{module.name}</h3><p className="mt-1 text-[10px] text-ink-500">{versionText(raw)}</p></div><span className={`rounded-full px-2 py-1 text-[10px] font-semibold ${unavailable?"bg-slate-100 text-slate-600":"bg-forest-100 text-forest-700"}`}>{unavailable?"Unavailable":"Available"}</span></div>
        {unavailable?<p className="mt-3 text-xs text-ink-600">{module.error??String(raw?.message??"This module returned no eligible suggestions.")}</p>:<><p className="mt-3 text-xs text-ink-700">{String(raw?.explanation??raw?.message??"Module output is available; inspect the source payload for its explanation and limitations.")}</p><div className="mt-2 grid grid-cols-2 gap-2 text-[11px]"><div className="rounded bg-forest-50 p-2">Candidate items: {Array.isArray(raw?.leads)?raw.leads.length:Array.isArray(raw?.suggestions)?raw.suggestions.length:Array.isArray(raw?.candidates)?raw.candidates.length:"Not reported"}</div><div className="rounded bg-forest-50 p-2">Generated score: {scores.length?scores.join(", "):"Not reported; no common probability inferred"}</div></div><div className="mt-2 grid gap-2 text-[11px] sm:grid-cols-3"><div className="rounded border p-2"><b>Supporting indicators</b><p className="mt-1 break-words">{supporting.length?supporting.join(" · "):"Not reported separately by this module."}</p></div><div className="rounded border p-2"><b>Contradictory indicators</b><p className="mt-1 break-words">{contradictory.length?contradictory.join(" · "):"Not reported separately by this module."}</p></div><div className="rounded border p-2"><b>Missing information / gaps</b><p className="mt-1 break-words">{missing.length?missing.join(" · "):"Not reported separately by this module."}</p></div></div><div className="mt-2 text-[11px]">Evidence provenance references: {ids.length} {ids.length===0&&"(none returned)"}</div><details className="mt-3"><summary className="cursor-pointer text-xs font-semibold text-forest-700">Inspect original module payload and provenance</summary><pre className="mt-2 max-h-80 overflow-auto whitespace-pre-wrap break-words rounded-lg bg-slate-50 p-3 text-[10px]">{JSON.stringify(raw,null,2)}</pre></details>{ids.length>0&&<div className="mt-2 flex flex-wrap gap-1">{ids.map((id)=><Link key={id} to={`/police/evidence/${id}`} className="rounded border px-2 py-1 text-[10px] text-forest-700">Open evidence {id.slice(0,8)}</Link>)}</div>}</>}
      </article>;
    })}</div>
    <p className="rounded-xl border border-[#DCE6E0] bg-forest-50 p-3 text-[11px] text-ink-600">M1/M2 overlap is compared only by source/target references. M3–M7 have different output types and are not forced into a shared score or probability. Investigators must inspect provenance and remain responsible for all decisions.</p>
  </section>;
}
