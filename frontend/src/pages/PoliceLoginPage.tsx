import React, { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ArrowLeft, Lock } from "lucide-react";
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
    <div className="flex min-h-screen items-center justify-center bg-forest-50 px-4 py-10 text-ink-900">
      <div className="w-full max-w-md rounded-[var(--radius)] border-[1px] border-[#DCE6E0] bg-white p-8 shadow-card">
        <Link
          to="/"
          className="mb-6 inline-flex items-center gap-1.5 text-xs font-medium text-ink-500 hover:text-forest-700"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          Back to portal selection
        </Link>

        <div className="mb-6">
          <AegisLogo size="md" variant="light-bg" />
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
              type="password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="w-full rounded-xl border border-[#DCE6E0] bg-white px-3.5 py-2.5 text-sm text-ink-900 outline-none focus:border-forest-700 focus:ring-2 focus:ring-forest-700/20"
              placeholder="••••••••••••"
            />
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
  );
}
