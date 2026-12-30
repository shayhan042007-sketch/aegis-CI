import React, { useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import {
  LayoutDashboard,
  ClipboardList,
  Briefcase,
  ShieldCheck,
  Network,
  Bot,
  FileText,
  Settings,
  Activity,
  BrainCircuit,
  LogOut,
  Menu,
  X,
  ChevronLeft,
  ChevronRight,
} from "lucide-react";
import { useAuth } from "../auth/AuthContext";
import { AegisLogo } from "../components/AegisLogo";

interface PortalLayoutProps {
  portalTitle: string;
  portalSubtitle: string;
  children: React.ReactNode;
}

export function PortalLayout({ portalTitle, portalSubtitle, children }: PortalLayoutProps) {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);

  const handleLogout = async () => {
    await logout();
    navigate("/");
  };

  // Extract active caseId when inside /police/cases/:id...
  const caseMatch = location.pathname.match(/^\/police\/cases\/([0-9a-fA-F-]{36})/);
  const activeCaseId = caseMatch ? caseMatch[1] : null;

  // Complainant Portal uses a clean top-bar layout
  if (user?.role === "COMPLAINANT") {
    return (
      <div className="min-h-screen bg-forest-50 text-ink-900">
        <header className="border-b border-[#DCE6E0] bg-white">
          <div className="mx-auto flex max-w-6xl items-center justify-between px-6 py-3.5">
            <Link to="/complainant" title="Back to Dashboard" aria-label="Back to Dashboard">
              <AegisLogo size="sm" variant="light-bg" />
            </Link>

            <div className="flex items-center gap-4">
              <nav className="hidden items-center gap-2 sm:flex">
                <Link
                  to="/complainant"
                  className={`rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                    location.pathname === "/complainant"
                      ? "bg-forest-100 text-forest-700"
                      : "text-ink-700 hover:bg-forest-50"
                  }`}
                >
                  My Complaints
                </Link>
                <Link
                  to="/complainant/new"
                  className={`rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                    location.pathname === "/complainant/new"
                      ? "bg-forest-700 text-white"
                      : "bg-forest-700/10 text-forest-700 hover:bg-forest-700 hover:text-white"
                  }`}
                >
                  + Submit Complaint
                </Link>
              </nav>
              <div className="hidden text-right md:block">
                <div className="text-xs font-semibold text-ink-900">{user.full_name}</div>
                <div className="text-[11px] text-ink-500">{user.email}</div>
              </div>
              <button
                type="button"
                onClick={handleLogout}
                className="inline-flex items-center gap-1.5 rounded-lg border border-[#DCE6E0] bg-white px-3 py-1.5 text-xs font-medium text-ink-700 transition hover:border-forest-500 hover:text-forest-900"
              >
                <LogOut className="h-3.5 w-3.5" />
                Sign out
              </button>
            </div>
          </div>
        </header>
        <main className="mx-auto max-w-6xl px-6 py-8">{children}</main>
      </div>
    );
  }

  // Police Investigation Workbench & Admin Console: Forest-Green Sidebar + Light Workspace
  const mainNav =
    user?.role === "ADMIN"
      ? [
          { label: "Admin Console", to: "/admin", icon: Settings },
          { label: "Case Assignments", to: "/admin/assignments", icon: Briefcase },
          { label: "Audit Trail", to: "/admin/audit-trail", icon: ShieldCheck },
          { label: "Intelligence Monitoring", to: "/admin/intelligence-monitoring", icon: Activity },
        ]
      : [
          { label: "Dashboard", to: "/police", icon: LayoutDashboard },
          { label: "Complaint Queue", to: "/police/queue", icon: ClipboardList },
          { label: "My Investigations", to: "/police/cases", icon: Briefcase },
          { label: "Neural Intelligence", to: "/police/intelligence-centre", icon: BrainCircuit },
        ];

  const caseNav = activeCaseId
    ? [
        { label: "Case Overview & Evidence", to: `/police/cases/${activeCaseId}`, icon: Briefcase },
        {
          label: "Intelligence Analysis",
          to: `/police/cases/${activeCaseId}/intelligence`,
          icon: Network,
        },
        { label: "APCI Claim Review", to: `/police/cases/${activeCaseId}/apci`, icon: ShieldCheck },
        { label: "AI Assistant", to: `/police/cases/${activeCaseId}/assistant`, icon: Bot },
        { label: "Investigation Reports", to: `/police/cases/${activeCaseId}/reports`, icon: FileText },
      ]
    : [];

  const isNavActive = (to: string) => {
    if (to === "/police" || to === "/admin") return location.pathname === to;
    if (activeCaseId && to === `/police/cases/${activeCaseId}`) {
      return location.pathname === to;
    }
    return location.pathname.startsWith(to);
  };

  const sidebarContent = (
    <div className="flex h-full flex-col justify-between bg-forest-950 text-white">
      <div>
        <div className="flex items-center justify-between border-b border-white/10 px-4 py-4">
          <Link
            to={user?.role === "ADMIN" ? "/admin" : "/police"}
            title="Back to Dashboard"
            aria-label="Back to Dashboard"
          >
            <AegisLogo size="sm" variant="dark-bg" showText={!collapsed} />
          </Link>
          <button
            type="button"
            onClick={() => setCollapsed((c) => !c)}
            className="hidden rounded-lg p-1.5 text-emerald-200/80 hover:bg-white/10 lg:block"
            title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          >
            {collapsed ? <ChevronRight className="h-4 w-4" /> : <ChevronLeft className="h-4 w-4" />}
          </button>
        </div>

        <div className="space-y-6 px-3 py-5">
          <div>
            {!collapsed && (
              <div className="mb-2 px-3 text-[10px] font-semibold uppercase tracking-[.16em] text-slate-500">
                Workspace
              </div>
            )}
            <nav className="space-y-1">
              {mainNav.map((item) => {
                const Icon = item.icon;
                const active = isNavActive(item.to);
                return (
                  <Link
                    key={item.to}
                    to={item.to}
                    onClick={() => setMobileOpen(false)}
                    className={`flex items-center gap-3 rounded-xl px-3 py-2.5 text-xs font-medium transition ${
                      active
                        ? "bg-white/10 text-white shadow-sm ring-1 ring-white/10"
                        : "text-slate-300 hover:bg-white/5 hover:text-white"
                    }`}
                  >
                    <Icon className="h-4 w-4 shrink-0" />
                    {!collapsed && <span className="truncate">{item.label}</span>}
                  </Link>
                );
              })}
            </nav>
          </div>

          {caseNav.length > 0 && (
            <div>
              {!collapsed && (
                <div className="mb-2 px-3 text-[10px] font-semibold uppercase tracking-[.16em] text-slate-500">
                  Case Workspace
                </div>
              )}
              <nav className="space-y-1">
                {caseNav.map((item) => {
                  const Icon = item.icon;
                  const active = isNavActive(item.to);
                  return (
                    <Link
                      key={item.to}
                      to={item.to}
                      onClick={() => setMobileOpen(false)}
                      className={`flex items-center gap-3 rounded-xl px-3 py-2.5 text-xs font-medium transition ${
                        active
                          ? "bg-white/10 text-white ring-1 ring-[#C69A35]/50"
                          : "text-slate-300 hover:bg-white/5 hover:text-white"
                      }`}
                    >
                      <Icon className="h-4 w-4 shrink-0" />
                      {!collapsed && <span className="truncate">{item.label}</span>}
                    </Link>
                  );
                })}
              </nav>
            </div>
          )}
        </div>
      </div>

      {user && (
        <div className="border-t border-white/10 p-3">
          {!collapsed && (
            <div className="mb-2.5 rounded-xl bg-forest-950/60 px-3 py-2.5">
              <div className="truncate text-xs font-semibold text-white">{user.full_name}</div>
              <div className="truncate text-[11px] text-slate-400">
                {user.role} • {user.email}
              </div>
            </div>
          )}
          <button
            type="button"
            onClick={handleLogout}
            className="flex w-full items-center justify-center gap-2 rounded-xl border border-white/15 bg-white/5 px-3 py-2 text-xs font-medium text-slate-300 transition hover:bg-white/10 hover:text-white"
          >
            <LogOut className="h-3.5 w-3.5 shrink-0" />
            {!collapsed && <span>Sign Out</span>}
          </button>
        </div>
      )}
    </div>
  );

  return (
    <div className="flex min-h-screen bg-forest-50 text-ink-900">
      {/* Desktop Sidebar */}
      <aside
        className={`hidden shrink-0 transition-all duration-200 lg:block ${
          collapsed ? "w-20" : "w-64"
        }`}
      >
        <div className="sticky top-0 h-screen">{sidebarContent}</div>
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div className="w-64">{sidebarContent}</div>
          <div
            className="flex-1 bg-black/40"
            onClick={() => setMobileOpen(false)}
          />
        </div>
      )}

      {/* Main Workspace */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex items-center justify-between border-b border-[#DCE3EC] bg-white/95 px-6 py-3.5 backdrop-blur">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              className="rounded-lg border border-[#DCE6E0] p-1.5 text-ink-700 lg:hidden"
            >
              {mobileOpen ? <X className="h-4 w-4" /> : <Menu className="h-4 w-4" />}
            </button>
            <div>
              <div className="flex items-center gap-2">
                <span className="text-sm font-bold text-ink-900">{portalTitle}</span>
                <span className="rounded-full bg-[#F5F0E3] px-2.5 py-0.5 text-[10px] font-semibold text-[#8A6720]">
                  {user?.role === "ADMIN" ? "Administration" : "Investigation workspace"}
                </span>
              </div>
              <p className="text-xs text-ink-500">{portalSubtitle}</p>
            </div>
          </div>
        </header>

        <main className="mx-auto w-full max-w-7xl flex-1 px-6 py-6">{children}</main>
      </div>
    </div>
  );
}
