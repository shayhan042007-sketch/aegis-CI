import React, { useEffect, useState } from "react";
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
  Bell,
  Search,
} from "lucide-react";
import { useAuth } from "../auth/AuthContext";
import { AegisLogo } from "../components/AegisLogo";
import { apiRequest } from "../api/client";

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
  const [searchOpen, setSearchOpen] = useState(false);
  const [searchText, setSearchText] = useState("");
  const [searchResults, setSearchResults] = useState<{kind:string;id:string;title:string;description:string;path:string}[]>([]);
  const [searchError, setSearchError] = useState("");
  const [notificationsOpen, setNotificationsOpen] = useState(false);
  const [notifications, setNotifications] = useState<{id:string;title:string;body:string;resource_path:string|null;is_read:boolean;created_at:string}[]>([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [shortcutsOpen, setShortcutsOpen] = useState(false);

  useEffect(() => {
    if (!user || (user.role !== "IO" && user.role !== "ADMIN")) return;
    const load = () => apiRequest<{items: typeof notifications; unread_count:number}>("/police/notifications?limit=30")
      .then((data) => { setNotifications(data.items); setUnreadCount(data.unread_count); }).catch(() => undefined);
    if (user.role === "IO") { void load(); }
    const notificationTimer = user.role === "IO" ? window.setInterval(() => { void load(); }, 60_000) : null;
    const onKeyDown = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement | null;
      const typing = !!target && (target.matches("input, textarea, select") || target.isContentEditable);
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k" && user?.role === "IO") { event.preventDefault(); setSearchOpen(true); return; }
      if (event.key === "Escape") { setSearchOpen(false); setShortcutsOpen(false); setNotificationsOpen(false); return; }
      if (event.key === "?" && !typing) { setShortcutsOpen(true); return; }
      if (typing) return;
      if (event.key.toLowerCase() === "g") {
        const next = (e: KeyboardEvent) => {
          window.removeEventListener("keydown", next);
          if (e.key.toLowerCase() === "d") navigate(user?.role === "ADMIN" ? "/admin" : "/police");
          if (e.key.toLowerCase() === "c" && user?.role === "IO") navigate("/police/cases");
          if (e.key.toLowerCase() === "i" && user?.role === "IO") navigate("/police/intelligence-centre");
          if (e.key.toLowerCase() === "n" && user?.role === "IO") { setNotificationsOpen(true); void load(); }
        };
        window.addEventListener("keydown", next, { once: true });
        window.setTimeout(() => window.removeEventListener("keydown", next), 900);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => { window.removeEventListener("keydown", onKeyDown); if(notificationTimer!==null)window.clearInterval(notificationTimer); };
  }, [navigate, user]);

  useEffect(() => {
    if (!searchOpen || searchText.trim().length < 2) { setSearchResults([]); setSearchError(""); return; }
    let active = true;
    const timer = window.setTimeout(() => apiRequest<{items: typeof searchResults}>(`/police/search?q=${encodeURIComponent(searchText.trim())}`)
      .then((data) => { if (active) { setSearchResults(data.items); setSearchError(""); } })
      .catch((err: Error) => { if (active) setSearchError(err.message); }), 180);
    return () => { active = false; window.clearTimeout(timer); };
  }, [searchOpen, searchText]);

  const markNotificationRead = async (item: (typeof notifications)[number]) => {
    try {
      if (!item.is_read) { await apiRequest(`/police/notifications/${item.id}/read`, {method:"POST"}); }
      if (item.resource_path) navigate(item.resource_path);
      const data = await apiRequest<{items: typeof notifications; unread_count:number}>("/police/notifications?limit=30");
      setNotifications(data.items); setUnreadCount(data.unread_count); setNotificationsOpen(false);
    } catch { /* keep the panel usable if the request fails */ }
  };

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
          {user?.role === "IO" && <div className="relative flex items-center gap-2">
            {user?.role === "IO" && <button type="button" onClick={() => { setSearchOpen(true); setSearchText(""); }} className="hidden sm:flex items-center gap-2 rounded-lg border border-[#DCE3EC] px-3 py-2 text-xs text-ink-500 hover:bg-forest-50" aria-label="Open universal search"><Search className="h-3.5 w-3.5"/>Search <kbd className="rounded border px-1">Ctrl K</kbd></button>}
            <button type="button" onClick={async () => { const data = await apiRequest<{items: typeof notifications; unread_count:number}>("/police/notifications?limit=30"); setNotifications(data.items); setUnreadCount(data.unread_count); setNotificationsOpen((open) => !open); }} className="relative rounded-lg border border-[#DCE3EC] p-2 text-ink-700 hover:bg-forest-50" aria-label={`Notifications, ${unreadCount} unread`}><Bell className="h-4 w-4"/>{unreadCount > 0 && <span className="absolute -right-1 -top-1 min-w-4 rounded-full bg-[#C69A35] px-1 text-center text-[9px] font-bold text-white">{unreadCount}</span>}</button>
            {notificationsOpen && <div className="absolute right-0 top-11 z-50 w-80 rounded-xl border border-[#DCE3EC] bg-white p-2 shadow-xl"><div className="flex justify-between px-2 py-2 text-xs font-bold"><span>Notifications</span><button onClick={async () => { await apiRequest("/police/notifications/read-all", {method:"POST"}); setUnreadCount(0); setNotifications((rows) => rows.map((row) => ({...row,is_read:true}))); }} className="text-forest-700">Mark all read</button></div>{notifications.length === 0 ? <p className="p-3 text-xs text-ink-500">No notifications yet.</p> : notifications.map((item) => <button key={item.id} onClick={() => void markNotificationRead(item)} className="block w-full rounded-lg px-2 py-2 text-left hover:bg-forest-50"><span className="block text-xs font-semibold">{item.title}{!item.is_read && <i className="ml-2 inline-block h-1.5 w-1.5 rounded-full bg-[#C69A35]"/>}</span><span className="mt-1 block text-[11px] text-ink-500">{item.body}</span><time className="text-[10px] text-ink-400">{new Date(item.created_at).toLocaleString()}</time></button>)}</div>}
          </div>}
        </header>

        <main className="mx-auto w-full max-w-7xl flex-1 px-6 py-6">{children}</main>
      </div>
      {searchOpen && <div className="fixed inset-0 z-[70] bg-forest-950/40 p-4 pt-[12vh]" onMouseDown={(event) => { if (event.target === event.currentTarget) setSearchOpen(false); }}><div role="dialog" aria-modal="true" aria-label="Universal search" className="mx-auto max-w-2xl overflow-hidden rounded-2xl border border-[#DCE3EC] bg-white shadow-2xl"><div className="flex items-center gap-3 border-b p-4"><Search className="h-4 w-4 text-forest-700"/><input autoFocus value={searchText} onChange={(event) => setSearchText(event.target.value)} onKeyDown={(event) => {if(event.key === "Escape") setSearchOpen(false);}} placeholder="Search authorized cases, entities, evidence, and records" className="min-w-0 flex-1 text-sm outline-none"/><kbd className="text-[10px] text-ink-400">ESC</kbd></div><div className="max-h-[55vh] overflow-auto p-2">{searchText.trim().length < 2 ? <p className="p-4 text-xs text-ink-500">Enter at least two characters.</p> : searchError ? <p className="p-4 text-xs text-red-700">{searchError}</p> : searchResults.length === 0 ? <p className="p-4 text-xs text-ink-500">Searching or no matching authorized records.</p> : searchResults.map((item) => <button key={`${item.kind}:${item.id}`} onClick={() => {setSearchOpen(false);navigate(item.path);}} className="block w-full rounded-lg p-3 text-left hover:bg-forest-50"><span className="mr-2 rounded bg-[#F5F0E3] px-2 py-0.5 text-[10px] uppercase text-[#8A6720]">{item.kind}</span><span className="text-xs font-bold">{item.title}</span><span className="mt-1 block pl-1 text-[11px] text-ink-500">{item.description}</span></button>)}</div></div></div>}
      {shortcutsOpen && <div className="fixed inset-0 z-[70] grid place-items-center bg-forest-950/40 p-4" onMouseDown={(event) => {if(event.target===event.currentTarget)setShortcutsOpen(false);}}><div role="dialog" aria-modal="true" aria-labelledby="shortcut-title" className="w-full max-w-md rounded-2xl bg-white p-6 shadow-2xl"><h2 id="shortcut-title" className="text-base font-bold">Keyboard shortcuts</h2><dl className="mt-4 space-y-3 text-xs"><div className="flex justify-between"><dt>Universal search</dt><dd><kbd>Ctrl K</kbd></dd></div><div className="flex justify-between"><dt>Dashboard</dt><dd><kbd>G</kbd> then <kbd>D</kbd></dd></div><div className="flex justify-between"><dt>Cases</dt><dd><kbd>G</kbd> then <kbd>C</kbd></dd></div><div className="flex justify-between"><dt>Intelligence centre</dt><dd><kbd>G</kbd> then <kbd>I</kbd></dd></div><div className="flex justify-between"><dt>Notifications</dt><dd><kbd>G</kbd> then <kbd>N</kbd></dd></div><div className="flex justify-between"><dt>Show this help</dt><dd><kbd>?</kbd></dd></div></dl><button onClick={() => setShortcutsOpen(false)} className="mt-6 rounded-lg bg-forest-700 px-4 py-2 text-xs font-semibold text-white">Close</button></div></div>}
    </div>
  );
}
