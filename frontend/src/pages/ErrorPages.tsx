import { Link } from "react-router-dom";
import { ShieldAlert, Ban } from "lucide-react";

export function UnauthorizedPage() {
  return (
    <div className="flex min-h-screen items-center justify-center bg-forest-50 px-4 text-ink-900">
      <div className="max-w-md rounded-2xl border border-[#DCE6E0] bg-white p-8 text-center shadow-card">
        <ShieldAlert className="mx-auto mb-4 h-10 w-10 text-amber-600" />
        <h1 className="mb-2 text-xl font-bold text-ink-900">401 — Sign In Required</h1>
        <p className="mb-6 text-sm text-ink-500">
          Your session has expired or you are not signed in. Please sign in through the appropriate
          portal.
        </p>
        <div className="flex flex-col gap-2.5">
          <Link
            to="/police/login"
            className="inline-block rounded-xl bg-forest-700 px-5 py-2.5 text-sm font-semibold text-white hover:bg-forest-600"
          >
            Police Workbench Sign In
          </Link>
          <Link
            to="/complainant/login"
            className="inline-block rounded-xl border border-[#DCE6E0] bg-white px-5 py-2.5 text-sm font-semibold text-ink-900 hover:bg-forest-50"
          >
            Complainant Portal Sign In
          </Link>
          <Link
            to="/"
            className="mt-1 inline-block text-xs font-medium text-ink-500 hover:text-forest-700"
          >
            Return to Portal Selection
          </Link>
        </div>
      </div>
    </div>
  );
}

export function ForbiddenPage() {
  return (
    <div className="flex min-h-screen items-center justify-center bg-forest-50 px-4 text-ink-900">
      <div className="max-w-md rounded-2xl border border-rose-200 bg-white p-8 text-center shadow-card">
        <Ban className="mx-auto mb-4 h-10 w-10 text-rose-600" />
        <h1 className="mb-2 text-xl font-bold text-ink-900">403 — Access Restricted</h1>
        <p className="mb-6 text-sm text-ink-500">
          Your account role does not have permission to view this portal or resource.
        </p>
        <Link
          to="/"
          className="inline-block rounded-xl border border-[#DCE6E0] bg-forest-50 px-5 py-2.5 text-sm font-semibold text-ink-900 hover:border-forest-500"
        >
          Return Home
        </Link>
      </div>
    </div>
  );
}
