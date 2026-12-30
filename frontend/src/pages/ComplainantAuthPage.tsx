import React, { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ArrowLeft, Eye, EyeOff } from "lucide-react";
import { ApiError } from "../api/client";
import { useAuth } from "../auth/AuthContext";
import { AegisLogo } from "../components/AegisLogo";
import { ErrorAlert } from "../components/UiPrimitives";

export function ComplainantAuthPage({ mode }: { mode: "login" | "register" }) {
  const { loginComplainant, registerComplainant } = useAuth();
  const navigate = useNavigate();

  const [fullName, setFullName] = useState("");
  const [phoneNumber, setPhoneNumber] = useState("");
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
      if (mode === "login") {
        await loginComplainant(email, password);
      } else {
        await registerComplainant({
          full_name: fullName,
          email,
          phone_number: phoneNumber,
          password,
        });
      }
      navigate("/complainant", { replace: true });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Authentication failed.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-forest-50 px-4 py-10 text-ink-900">
      <div className="w-full max-w-md rounded-2xl border border-[#DCE6E0] bg-white p-8 shadow-card">
        <Link
          to="/"
          className="mb-6 inline-flex items-center gap-1.5 text-xs font-medium text-ink-500 hover:text-forest-700"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          Back to portal selection
        </Link>

        <div className="mb-6">
          <AegisLogo size="md" variant="light-bg" />
          <h1 className="mt-4 text-xl font-bold text-ink-900">
            {mode === "login" ? "Complainant Sign In" : "Create Complainant Account"}
          </h1>
          <p className="mt-1 text-xs text-ink-500">
            {mode === "login"
              ? "Sign in to submit complaints or track your reference number."
              : "Register to file a cybercrime complaint and receive status updates."}
          </p>
        </div>

        {error && (
          <div className="mb-4">
            <ErrorAlert message={error} />
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          {mode === "register" && (
            <>
              <div>
                <label className="mb-1 block text-xs font-semibold text-ink-700">Full Name</label>
                <input
                  type="text"
                  required
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  className="w-full rounded-xl border border-[#DCE6E0] bg-forest-50/50 px-3.5 py-2.5 text-sm text-ink-900 outline-none focus:border-forest-700 focus:bg-white"
                  placeholder="Enter your full name"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold text-ink-700">
                  Mobile Number (Synthetic for Demo)
                </label>
                <input
                  type="text"
                  required
                  value={phoneNumber}
                  onChange={(e) => setPhoneNumber(e.target.value)}
                  className="w-full rounded-xl border border-[#DCE6E0] bg-forest-50/50 px-3.5 py-2.5 text-sm text-ink-900 outline-none focus:border-forest-700 focus:bg-white"
                  placeholder="+91-90000-00000"
                />
              </div>
            </>
          )}

          <div>
            <label className="mb-1 block text-xs font-semibold text-ink-700">Email Address</label>
            <input
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="w-full rounded-xl border border-[#DCE6E0] bg-forest-50/50 px-3.5 py-2.5 text-sm text-ink-900 outline-none focus:border-forest-700 focus:bg-white"
              placeholder="complainant1@example.test"
            />
          </div>

          <div>
            <label className="mb-1 block text-xs font-semibold text-ink-700">Password</label>
            <input
              type={showPassword ? "text" : "password"}
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="w-full rounded-xl border border-[#DCE6E0] bg-forest-50/50 px-3.5 py-2.5 pr-11 text-sm text-ink-900 outline-none focus:border-forest-700 focus:bg-white"
              placeholder="••••••••••••"
            />
            <button type="button" onClick={() => setShowPassword((visible) => !visible)} aria-label={showPassword ? "Hide password" : "Show password"} className="-mt-9 mr-3 flex h-7 w-7 items-center justify-center float-right text-ink-500 hover:text-forest-700">{showPassword ? <EyeOff className="h-4 w-4"/> : <Eye className="h-4 w-4"/>}</button>
            {mode === "register" && (
              <p className="mt-1 text-[11px] text-ink-500">
                Minimum 10 characters with uppercase, lowercase, digit, and special character.
              </p>
            )}
          </div>

          <button
            type="submit"
            disabled={submitting}
            className="w-full rounded-xl bg-forest-700 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-forest-600 disabled:opacity-50"
          >
            {submitting
              ? "Please wait..."
              : mode === "login"
                ? "Sign In to Complainant Portal"
                : "Create Account"}
          </button>
        </form>

        <div className="mt-6 border-t border-[#E6EFEA] pt-4 text-center text-xs text-ink-500">
          {mode === "login" ? (
            <>
              Need an account?{" "}
              <Link to="/complainant/register" className="font-semibold text-forest-700 hover:underline">
                Register here
              </Link>
            </>
          ) : (
            <>
              Already registered?{" "}
              <Link to="/complainant/login" className="font-semibold text-forest-700 hover:underline">
                Sign in
              </Link>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
