import React, { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ArrowLeft, Eye, EyeOff, Lock, ShieldCheck } from "lucide-react";
import { ApiError } from "../api/client";
import { useAuth } from "../auth/AuthContext";
import { AegisLogo } from "../components/AegisLogo";
import { ErrorAlert } from "../components/UiPrimitives";

export function PoliceLoginPage() {
  const { loginPolice } = useAuth();
  const navigate = useNavigate();

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [showPassword, setShowPassword] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      const user = await loginPolice(email, password);
      if (user.role === "ADMIN") {
        navigate("/admin", { replace: true });
      } else {
        navigate("/police", { replace: true });
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Authentication failed.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="grid min-h-screen bg-forest-50 text-ink-900 lg:grid-cols-[1.05fr_.95fr]">
      <aside className="relative hidden overflow-hidden bg-forest-950 px-12 py-10 text-white lg:flex lg:flex-col lg:justify-between xl:px-20">
        <div className="absolute -right-36 -top-32 h-[34rem] w-[34rem] rounded-full border border-white/10"/><div className="absolute -right-20 -top-16 h-[26rem] w-[26rem] rounded-full border border-[#C69A35]/25"/>
        <Link to="/" className="relative w-fit"><AegisLogo size="md" variant="dark-bg"/></Link>
        <div className="relative max-w-xl pb-14"><div className="mb-5 inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/5 px-3 py-1.5 text-[10px] font-semibold uppercase tracking-[.16em] text-[#E1BB62]"><ShieldCheck className="h-3.5 w-3.5"/>Restricted access</div><h1 className="text-4xl font-bold leading-tight tracking-tight">A secure workspace for evidence-led investigation.</h1><p className="mt-5 max-w-lg text-sm leading-relaxed text-slate-300">Manage assigned cases, review source-linked intelligence, and record investigator decisions through a role-controlled workflow.</p></div>
        <div className="relative text-[10px] text-slate-400">AEGIS-CI · Authorized personnel only</div>
      </aside>
      <div className="flex items-center justify-center px-4 py-10 sm:px-8">
      <div className="w-full max-w-md rounded-[var(--radius)] border border-[#DCE3EC] bg-white p-7 shadow-xl sm:p-9">
        <Link
          to="/"
          className="mb-6 inline-flex items-center gap-1.5 text-xs font-medium text-ink-500 hover:text-forest-700"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          Back to portal selection
        </Link>

        <div className="mb-6">
          <div className="mb-3 lg:hidden"><AegisLogo size="md" variant="light-bg" /></div>
          <div className="mt-4 flex items-center gap-2">
            <Lock className="h-4 w-4 text-forest-700" />
            <h1 className="text-xl font-bold text-ink-900">Police Workbench Sign In</h1>
          </div>
          <p className="mt-1 text-xs text-ink-500">
            Restricted access for provisioned Investigating Officers &amp; Administrators.
          </p>
        </div>

        {error && (
          <div className="mb-4">
            <ErrorAlert message={error} />
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="mb-1 block text-xs font-semibold text-ink-700">Officer Email</label>
            <input
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="w-full rounded-xl border border-[#DCE6E0] bg-white px-3.5 py-2.5 text-sm text-ink-900 outline-none focus:border-forest-700 focus:ring-2 focus:ring-forest-700/20"
              placeholder="io1@example.test"
            />
          </div>

          <div>
            <label className="mb-1 block text-xs font-semibold text-ink-700">Password</label>
            <input
              type={showPassword ? "text" : "password"}
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="w-full rounded-xl border border-[#DCE3EC] bg-white px-3.5 py-2.5 pr-11 text-sm text-ink-900 outline-none focus:border-forest-700 focus:ring-2 focus:ring-forest-700/20"
              placeholder="••••••••••••"
            />
            <button type="button" onClick={() => setShowPassword((visible) => !visible)} aria-label={showPassword ? "Hide password" : "Show password"} className="-mt-9 mr-3 flex h-7 w-7 items-center justify-center float-right text-ink-500 hover:text-forest-700">{showPassword ? <EyeOff className="h-4 w-4"/> : <Eye className="h-4 w-4"/>}</button>
          </div>

          <button
            type="submit"
            disabled={submitting}
            className="w-full rounded-xl bg-forest-700 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-forest-600 disabled:opacity-50"
          >
            {submitting ? "Authenticating..." : "Sign In to Investigation Workbench"}
          </button>
        </form>

        <p className="mt-6 border-t border-[#E6EFEA] pt-4 text-center text-[11px] text-ink-500">
          Public registration is disabled. Officer accounts are provisioned by an Administrator.
        </p>
      </div>
      </div>
    </div>
  );
}
