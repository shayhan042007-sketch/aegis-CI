import { Link, Navigate } from "react-router-dom";
import { FileText, ShieldCheck, ArrowRight, AlertTriangle, CheckCircle2 } from "lucide-react";
import { useAuth } from "../auth/AuthContext";
import { AegisLogo } from "../components/AegisLogo";

export function LandingPage() {
  const { user, loading } = useAuth();

  if (!loading && user) {
    if (user.role === "COMPLAINANT") return <Navigate to="/complainant" replace />;
    if (user.role === "IO") return <Navigate to="/police" replace />;
    if (user.role === "ADMIN") return <Navigate to="/admin" replace />;
  }

  return (
    <div className="min-h-screen bg-forest-50 text-ink-900">
      {/* Top Bar */}
      <header className="border-b border-[#DCE6E0] bg-white">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-6 py-4">
          <AegisLogo size="md" variant="light-bg" />
          <span className="rounded-full border border-emerald-200 bg-forest-100 px-3 py-1 text-xs font-semibold text-forest-700">
            Local-First Prototype • Offline Mode
          </span>
        </div>
      </header>

      <main className="mx-auto max-w-5xl px-6 py-12">
        {/* Hero */}
        <section className="mb-10 rounded-2xl border border-[#DCE6E0] bg-white p-8 shadow-card">
          <div className="flex flex-col items-start gap-6 md:flex-row md:items-center">
            <div className="shrink-0 overflow-hidden rounded-2xl border border-[#DCE6E0] bg-white p-2 shadow-sm">
              <img
                src="/aegis-logo.jpg"
                alt="AEGIS-CI Official Logo"
                className="h-24 w-24 object-contain"
              />
            </div>
            <div>
              <div className="text-xs font-semibold uppercase tracking-wider text-forest-700">
                Autonomous Evidence Graph &amp; Investigation System
              </div>
              <h1 className="mt-1 text-2xl font-bold tracking-tight text-ink-900 sm:text-3xl">
                AEGIS-CI Cybercrime Investigation Platform
              </h1>
              <p className="mt-2 max-w-2xl text-sm leading-relaxed text-ink-700">
                A local-first, evidence-driven investigation platform built on{" "}
                <strong>Assumption-Aware, Proof-Carrying Investigation (APCI)</strong>. It helps
                citizens report cybercrime safely and assists officers in organising evidence,
                verifying findings, and generating traceable reports.
              </p>
            </div>
          </div>
        </section>

        {/* Two Portal Cards */}
        <div className="mb-8 grid gap-6 md:grid-cols-2">
          {/* Complainant Portal */}
          <div className="flex flex-col justify-between rounded-2xl border border-[#DCE6E0] bg-white p-7 shadow-card transition hover:border-forest-500">
            <div>
              <div className="mb-4 flex h-11 w-11 items-center justify-center rounded-xl bg-forest-100 text-forest-700">
                <FileText className="h-5 w-5" />
              </div>
              <h2 className="text-lg font-bold text-ink-900">Complainant Portal</h2>
              <p className="mt-2 text-sm leading-relaxed text-ink-500">
                Submit cybercrime complaints, upload supporting documents securely, and track
                approved status updates using your unique reference number.
              </p>
              <ul className="mt-4 space-y-1.5 text-xs text-ink-700">
                <li className="flex items-center gap-2">
                  <CheckCircle2 className="h-3.5 w-3.5 text-forest-700" />
                  Guided 6-step complaint submission wizard
                </li>
                <li className="flex items-center gap-2">
                  <CheckCircle2 className="h-3.5 w-3.5 text-forest-700" />
                  Private, encrypted-at-rest document uploads
                </li>
              </ul>
            </div>
            <div className="mt-6 flex flex-wrap gap-3">
              <Link
                to="/complainant/login"
                className="inline-flex items-center gap-2 rounded-xl bg-forest-700 px-5 py-2.5 text-sm font-semibold text-white transition hover:bg-forest-600"
              >
                Access Complainant Portal
                <ArrowRight className="h-4 w-4" />
              </Link>
              <Link
                to="/complainant/register"
                className="inline-flex items-center rounded-xl border border-[#DCE6E0] bg-forest-50 px-4 py-2.5 text-sm font-medium text-ink-900 transition hover:border-forest-500"
              >
                Register
              </Link>
            </div>
          </div>

          {/* Police Investigation Workbench */}
          <div className="flex flex-col justify-between rounded-2xl border border-forest-900 bg-forest-900 p-7 text-white shadow-card transition hover:bg-forest-950">
            <div>
              <div className="mb-4 flex h-11 w-11 items-center justify-center rounded-xl bg-white/10 text-emerald-300">
                <ShieldCheck className="h-5 w-5" />
              </div>
              <h2 className="text-lg font-bold text-white">Police Investigation Workbench</h2>
              <p className="mt-2 text-sm leading-relaxed text-emerald-100/80">
                Review submitted complaints, manage assigned investigations, analyse digital
                evidence, verify APCI claims, and generate evidence-backed PDF reports.
              </p>
              <ul className="mt-4 space-y-1.5 text-xs text-emerald-100/90">
                <li className="flex items-center gap-2">
                  <CheckCircle2 className="h-3.5 w-3.5 text-forest-500" />
                  Provisioned Investigating Officers &amp; Administrators only
                </li>
                <li className="flex items-center gap-2">
                  <CheckCircle2 className="h-3.5 w-3.5 text-forest-500" />
                  Strict role &amp; active case-assignment isolation
                </li>
              </ul>
            </div>
            <div className="mt-6">
              <Link
                to="/police/login"
                className="inline-flex items-center gap-2 rounded-xl bg-forest-500 px-5 py-2.5 text-sm font-semibold text-white transition hover:bg-forest-600"
              >
                Access Police Workbench
                <ArrowRight className="h-4 w-4" />
              </Link>
            </div>
          </div>
        </div>

        {/* Local Prototype Notice */}
        <div className="flex items-start gap-3 rounded-2xl border border-amber-200 bg-amber-50 p-4 text-xs text-amber-900">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
          <p>
            <strong>Offline Local-First Prototype Notice:</strong> AEGIS-CI runs exclusively on this
            local workstation using synthetic demonstration data. It is not connected to NCRP,
            1930, banks, or telecom operators, and is not a substitute for official emergency
            reporting.
          </p>
        </div>
      </main>
    </div>
  );
}
