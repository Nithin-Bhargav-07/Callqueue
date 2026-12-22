import { useCallback, useEffect, useState } from "react";
import {
  CalendarClock,
  CircleHelp,
  Clock3,
  Inbox,
  List,
  LogOut,
  PhoneCall,
  RefreshCw,
  ShieldOff,
  Sparkles,
  Users,
} from "lucide-react";
import { api, errorMessage } from "./api";
import Login from "./Login";
import LeadQueue, { type Filter } from "./LeadQueue";
import CallWorkspace, { clearDrafts } from "./CallWorkspace";
import { excluded, type Lead } from "./types";

const nav = [
  { id: "queue", title: "Call queue", icon: Inbox },
  { id: "all", title: "All leads", icon: Users },
  { id: "scheduled", title: "Scheduled", icon: CalendarClock },
  { id: "excluded", title: "Do not contact", icon: ShieldOff },
] as const;

function Dashboard({ mode, onLogout }: { mode: string; onLogout: () => void }) {
  const [leads, setLeads] = useState<Lead[]>([]),
    [selected, setSelected] = useState<string | null>(null);
  const [filter, setFilter] = useState<Filter>("queue"),
    [search, setSearch] = useState("");
  const [now, setNow] = useState(Date.now()),
    [error, setError] = useState(""),
    [loading, setLoading] = useState(true),
    [refreshing, setRefreshing] = useState(false);
  const [help, setHelp] = useState(false);
  const refresh = useCallback(async () => {
    setRefreshing(true);
    setError("");
    try {
      const data = await api<{ leads: Lead[]; server_time: string }>("/leads");
      setLeads(data.leads);
      setNow(new Date(data.server_time).getTime());
      setSelected((s) =>
        s && data.leads.some((l) => l.id === s)
          ? s
          : (data.leads[0]?.id ?? null),
      );
    } catch (e) {
      setError(errorMessage(e));
      throw e;
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);
  useEffect(() => {
    refresh().catch(() => {});
  }, [refresh]);
  useEffect(() => {
    const id = window.setInterval(() => refresh().catch(() => {}), 60000);
    return () => clearInterval(id);
  }, [refresh]);
  const active = leads.find((l) => l.id === selected);
  const counts = {
    queue: leads.filter((l) => l.rank !== null).length,
    all: leads.length,
    scheduled: leads.filter(
      (l) =>
        !excluded(l) &&
        l.follow_up_at &&
        new Date(l.follow_up_at).getTime() > now,
    ).length,
    excluded: leads.filter(excluded).length,
  };
  const overdue = leads.filter(
    (l) =>
      l.rank !== null &&
      l.follow_up_at &&
      new Date(l.follow_up_at).getTime() <= now,
  ).length;
  const interested = leads.filter(
    (l) => l.rank !== null && ["HOT", "WARM"].includes(l.interest_level ?? ""),
  ).length;
  function handleFilter(next: Filter) {
    setFilter(next);
    setSearch("");
    const match = (l: Lead) =>
      next === "all" ||
      (next === "queue" && l.rank !== null) ||
      (next === "excluded" && excluded(l)) ||
      (next === "scheduled" &&
        !excluded(l) &&
        !!l.follow_up_at &&
        new Date(l.follow_up_at).getTime() > now);
    if (!active || !match(active))
      setSelected(leads.find(match)?.id ?? selected);
  }
  const date = new Intl.DateTimeFormat("en-IN", {
    weekday: "long",
    day: "numeric",
    month: "long",
    timeZone: "Asia/Kolkata",
  }).format(new Date(now));
  async function logout() {
    try {
      await api("/auth/logout", {});
      clearDrafts();
      onLogout();
    } catch (e) {
      setError(errorMessage(e));
    }
  }
  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <span className="brand-icon">
            <PhoneCall size={20} />
          </span>
          <span>
            callqueue<span className="brand-dot">.</span>
          </span>
        </div>
        <div className="workspace-caption">WORKSPACE</div>
        <nav aria-label="Main navigation">
          {nav.map((item) => (
            <button
              key={item.id}
              className={"nav-item " + (filter === item.id ? "active" : "")}
              aria-label={item.title}
              aria-current={filter === item.id ? "page" : undefined}
              onClick={() => handleFilter(item.id)}
            >
              <item.icon size={18} />
              <span>{item.title}</span>
              <small>{counts[item.id]}</small>
            </button>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <button className="nav-item" onClick={() => setHelp((v) => !v)}>
            <CircleHelp size={18} />
            <span>Workspace guide</span>
          </button>
          <button className="nav-item" aria-label="Sign out" onClick={logout}>
            <LogOut size={18} />
            <span>Sign out</span>
          </button>
          <div className="profile">
            <div className="profile-avatar">TC</div>
            <div>
              <strong>Telecaller</strong>
              <small>Lending operations</small>
            </div>
          </div>
        </div>
      </aside>
      <main className="main-area">
        <header className="topbar">
          <div className="breadcrumb">
            Workspace <span>/</span>{" "}
            <strong>{nav.find((n) => n.id === filter)?.title}</strong>
          </div>
          <div className="topbar-right">
            <span className={"ai-mode " + mode}>
              <Sparkles size={14} />
              {mode === "mock" ? "Mock AI" : "Gemini AI"}
            </span>
            <button
              className="icon-btn refresh"
              onClick={() => refresh().catch(() => {})}
              disabled={refreshing}
              aria-label="Refresh leads"
              title="Refresh leads"
            >
              <RefreshCw size={18} className={refreshing ? "spin" : ""} />
            </button>
          </div>
        </header>
        <div className="content">
          <div className="page-heading">
            <div>
              <p className="date-label">{date} · IST</p>
              <h1>Today's call queue</h1>
              <p>Follow up on time. Keep every conversation in context.</p>
            </div>
          </div>
          <div className="metrics">
            <div className="metric">
              <span className="metric-icon">
                <Inbox size={19} />
              </span>
              <div>
                <p>Ready to call</p>
                <strong>{counts.queue}</strong>
              </div>
              <span className="metric-detail">Eligible leads</span>
            </div>
            <div className="metric">
              <span className="metric-icon late">
                <Clock3 size={19} />
              </span>
              <div>
                <p>Overdue callbacks</p>
                <strong className="late-number">{overdue}</strong>
              </div>
              <span className="metric-detail">Prioritized first</span>
            </div>
            <div className="metric">
              <span className="metric-icon warm">
                <List size={19} />
              </span>
              <div>
                <p>Interested leads</p>
                <strong>{interested}</strong>
              </div>
              <span className="metric-detail">Hot & warm · eligible</span>
            </div>
          </div>
          {help && (
            <div className="guide">
              <strong>Workspace guide</strong>
              <p>
                Select a lead, log a call, optionally generate AI suggestions,
                review confirmed fields, and save. Overdue callbacks rank first,
                future callbacks and opted-out leads are excluded. Mock AI can
                simulate a failure without losing notes.
              </p>
              <button className="text-button" onClick={() => setHelp(false)}>
                Close guide
              </button>
            </div>
          )}
          {error && (
            <div role="alert" className="notice error">
              {error}
              <button
                className="text-button"
                onClick={() => refresh().catch(() => {})}
              >
                Retry
              </button>
            </div>
          )}
          {loading ? (
            <div className="loading panel">
              <RefreshCw size={22} className="spin" /> Loading leads…
            </div>
          ) : (
            <div className="workbench">
              <LeadQueue
                leads={leads}
                selected={selected}
                select={setSelected}
                now={now}
                filter={filter}
                setFilter={handleFilter}
                search={search}
                setSearch={setSearch}
              />
              {active ? (
                <CallWorkspace
                  key={active.id}
                  lead={active}
                  now={now}
                  mode={mode}
                  refresh={refresh}
                />
              ) : (
                <section className="panel empty">
                  <PhoneCall size={30} />
                  <h3>Select a lead</h3>
                </section>
              )}
            </div>
          )}
        </div>
      </main>
    </div>
  );
}
export default function App() {
  const [session, setSession] = useState<"loading" | "login" | "ready">(
      "loading",
    ),
    [mode, setMode] = useState("mock"),
    [error, setError] = useState("");
  const check = useCallback(() => {
    setError("");
    api<{ authenticated: boolean; ai_mode: string | null }>("/auth/session")
      .then((r) => {
        setMode(r.ai_mode || "mock");
        setSession(r.authenticated ? "ready" : "login");
      })
      .catch((e) => {
        setError(errorMessage(e));
        setSession("login");
      });
  }, []);
  useEffect(() => {
    check();
    const expire = () => setSession("login");
    window.addEventListener("session-expired", expire);
    return () => window.removeEventListener("session-expired", expire);
  }, [check]);
  if (session === "loading")
    return (
      <div className="initial-loading">
        <PhoneCall size={25} />
        <p>Loading workspace…</p>
      </div>
    );
  return session === "ready" ? (
    <Dashboard mode={mode} onLogout={() => setSession("login")} />
  ) : (
    <>
      {error && (
        <div className="connection-error" role="alert">
          {error}
        </div>
      )}
      <Login onLogin={check} />
    </>
  );
}
