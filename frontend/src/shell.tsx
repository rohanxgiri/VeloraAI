import { useQuery } from "@tanstack/react-query";
import {
  Bell, ChevronDown, ChevronLeft, ChevronRight, FileText, FolderOpen, LayoutGrid, ListChecks, Menu,
  Search, Settings, Sparkles, Users, LogOut, Activity, ArrowUpRight,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router";
import { ActivityList } from "./activity";
import { useWorkspace } from "./session";
import { Avatar, Button, Dialog, Empty, ErrorState, Skeleton, TextInput, clientPath } from "./ui";

const navigation = [
  { name: "Overview", to: "/", icon: LayoutGrid },
  { name: "Clients", to: "/clients", icon: Users },
  { name: "Tax workspace", to: "/tax", icon: ListChecks },
  { name: "Documents", to: "/documents", icon: FolderOpen },
  { name: "AI assistant", to: "/assistant", icon: Sparkles },
  { name: "Reports", to: "/reports", icon: FileText },
  { name: "Activity", to: "/activity", icon: Activity },
  { name: "Settings", to: "/settings", icon: Settings },
];

function Navigation({ collapsed = false }: { collapsed?: boolean }) {
  const { pathname } = useLocation();
  return <nav aria-label="Primary navigation" className="sidebar-navigation">
    {!collapsed && <div className="nav-heading">Workspace</div>}
    {navigation.map(({ name, to, icon: Icon }) =>
      <NavLink end={to === "/"} to={to} key={to} title={collapsed ? name : undefined}
        aria-label={collapsed ? name : undefined}
        className={({ isActive }) => isActive || (to === "/tax" && pathname.startsWith("/cases/")) ? "nav-link selected" : "nav-link"}>
        <Icon size={18} strokeWidth={1.75} aria-hidden="true" />{!collapsed && <span>{name}</span>}
      </NavLink>)}
  </nav>;
}

function SearchDialog({ close }: { close: () => void }) {
  const { api } = useWorkspace();
  const [search, setSearch] = useState("");
  const [q, setQuery] = useState("");
  useEffect(() => {
    const timer = window.setTimeout(() => setQuery(search.trim()), 180);
    return () => window.clearTimeout(timer);
  }, [search]);
  const result = useQuery({
    queryKey: ["clients", "search", q],
    queryFn: ({ signal }) => api.clients(q, undefined, 0, signal),
    enabled: !!q,
  });
  return <Dialog title="Search clients" close={close}>
    <label className="search-field"><Search size={18} aria-hidden="true" />
      <TextInput autoFocus aria-label="Name or client reference" value={search} maxLength={100}
        placeholder="Name or client reference" onChange={(event) => setSearch(event.target.value)} /></label>
    {!q && <p className="muted search-help">Search the clients in your workspace.</p>}
    {q && result.isPending && <Skeleton rows={2} />}
    {q && result.isError && <ErrorState error={result.error} retry={result.refetch} compact />}
    {q && result.data && (result.data.items.length ?
      <ul className="search-results">{result.data.items.slice(0, 8).map((client) => <li key={client.id}>
        <Link to={clientPath(client.id)} onClick={close}><Avatar name={client.display_name} />
          <span>{client.display_name}</span><ArrowUpRight size={16} aria-hidden="true" /></Link>
      </li>)}</ul> : <Empty title="No clients found" description="Try a different name or reference." />)}
    <Link className="text-link" to="/clients" onClick={close}>Open client directory <ChevronRight size={14} /></Link>
  </Dialog>;
}

export function Shell() {
  const { principal, logout } = useWorkspace();
  const location = useLocation();
  const [collapsed, setCollapsed] = useState(false);
  const [dialog, setDialog] = useState<"search" | "notifications" | "profile" | "menu" | null>(null);
  const main = useRef<HTMLElement>(null);
  const close = () => setDialog(null);
  const section = location.pathname.startsWith("/cases/") ? "Tax workspace" :
    navigation.find((item) => item.to === location.pathname || (item.to !== "/" && location.pathname.startsWith(`${item.to}/`)))?.name;
  const nested = location.pathname.split("/").filter(Boolean).length > 1;
  useEffect(() => {
    function shortcut(event: KeyboardEvent) {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setDialog((current) => current === "search" ? null : "search");
      }
    }
    window.addEventListener("keydown", shortcut);
    return () => window.removeEventListener("keydown", shortcut);
  }, []);
  useEffect(() => {
    setDialog(null);
    main.current?.focus({ preventScroll: true });
  }, [location.pathname]);

  return <div className={`app-frame ${collapsed ? "rail-collapsed" : ""}`}>
    <a className="skip-link" href="#main">Skip to main content</a>
    <aside className="sidebar">
      <Link className="brand" to="/" aria-label="Velora AI overview"><img src="/velora.svg" alt="" />
        {!collapsed && <span>Velora <small>AI</small></span>}</Link>
      <Navigation collapsed={collapsed} />
      <div className="sidebar-footer">
        {!collapsed && <div className="sidebar-mode"><span aria-hidden="true" /> Local workspace</div>}
        <Button className="collapse-button" variant="ghost" aria-label={collapsed ? "Expand navigation" : "Collapse navigation"}
          aria-expanded={!collapsed} onClick={() => setCollapsed(!collapsed)}>
          {collapsed ? <ChevronRight size={17} /> : <><ChevronLeft size={17} /> Collapse</>}
        </Button>
      </div>
    </aside>
    <div className="app-body">
      <header className="topbar">
        <Button className="mobile-menu icon-button" variant="ghost" onClick={() => setDialog("menu")} aria-label="Open navigation"><Menu size={21} /></Button>
        <nav className="breadcrumb" aria-label="Breadcrumb">
          {location.pathname === "/" ? <span>Workspace</span> : <Link to="/">Workspace</Link>}
          <ChevronRight size={13} aria-hidden="true" />
          {nested && section ? <Link to={section === "Clients" ? "/clients" : "/tax"}>{section}</Link> :
            <span aria-current="page">{section ?? "Page unavailable"}</span>}
          {nested && <><ChevronRight size={13} aria-hidden="true" /><span aria-current="page">{section === "Clients" ? "Client details" : "Case"}</span></>}
        </nav>
        <div className="topbar-actions">
          <Button className="global-search" onClick={() => setDialog("search")} aria-label="Search clients">
            <Search size={17} aria-hidden="true" /><span>Search clients</span><kbd>Ctrl K</kbd>
          </Button>
          <Link className="button button-ghost icon-button assistant-action" to="/assistant" aria-label="AI assistant"><Sparkles size={19} /></Link>
          <Button className="icon-button" variant="ghost" onClick={() => setDialog("notifications")} aria-label="Notifications"><Bell size={19} /></Button>
          <span className="header-divider" />
          <Button className="profile-button" variant="ghost" onClick={() => setDialog("profile")} aria-label="Account controls">
            <Avatar name={principal.id} /><span className="profile-label">CA account</span><ChevronDown size={15} aria-hidden="true" />
          </Button>
        </div>
      </header>
      <main id="main" className="main-content" tabIndex={-1} ref={main}><Outlet /></main>
      <footer className="main-footer"><span>Velora AI</span><span>Synthetic data workspace</span></footer>
    </div>
    {dialog === "search" && <SearchDialog close={close} />}
    {dialog === "notifications" && <Dialog title="Notifications" close={close} drawer>
      <ActivityList kind="NOTIFICATIONS" />
      <Link className="text-link" to="/activity" onClick={close}>Open activity <ChevronRight size={14} /></Link>
    </Dialog>}
    {dialog === "profile" && <Dialog title="Your account" close={close}>
      <div className="account-summary"><Avatar name={principal.id} /><div><strong>{principal.id}</strong><p>Chartered Accountant</p></div></div>
      <div className="dialog-actions"><Link className="button button-secondary" to="/settings" onClick={close}>Settings</Link>
        <Button onClick={logout}><LogOut size={16} /> Sign out</Button></div>
    </Dialog>}
    {dialog === "menu" && <Dialog title="Workspace navigation" close={close} drawer>
      <div className="mobile-navigation"><Navigation /></div>
    </Dialog>}
  </div>;
}
