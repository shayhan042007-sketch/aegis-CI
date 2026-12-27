import React from "react";
import { Navigate, useLocation } from "react-router-dom";
import { UserRole } from "../api/client";
import { useAuth } from "../auth/AuthContext";

interface ProtectedRouteProps {
  allowedRoles: UserRole[];
  children: React.ReactNode;
}

export function ProtectedRoute({ allowedRoles, children }: ProtectedRouteProps) {
  const { user, loading } = useAuth();
  const location = useLocation();

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-forest-50 text-ink-900">
        <div className="rounded-2xl border border-[#DCE6E0] bg-white px-6 py-4 text-sm font-medium shadow-card">
          Verifying session...
        </div>
      </div>
    );
  }

  if (!user) {
    return <Navigate to="/unauthorized" state={{ from: location.pathname }} replace />;
  }

  if (!allowedRoles.includes(user.role)) {
    return <Navigate to="/forbidden" replace />;
  }

  return <>{children}</>;
}
