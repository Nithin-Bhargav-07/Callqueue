import {
  ArrowDown,
  CalendarClock,
  ChevronRight,
  Clock3,
  Search,
  X,
} from "lucide-react";
import { excluded, money, time, statusLabels, type Lead } from "./types";
export type Filter = "queue" | "all" | "scheduled" | "excluded";

export function InterestPill({ value }: { value: Lead["interest_level"] }) {
  return (
    <span className={"interest " + (value?.toLowerCase() || "unknown")}>
      <i />
      {value ? value[0] + value.slice(1).toLowerCase() : "Unknown"}
    </span>
  );
}
export function LeadStatus({ lead, now }: { lead: Lead; now: number }) {
  const overdue =
    lead.follow_up_at &&
    new Date(lead.follow_up_at).getTime() <= now &&
    !excluded(lead);
  return (
    <span
      className={
        "status " +
        (overdue
          ? "overdue"
          : excluded(lead)
            ? "muted"
            : lead.status === "CALL_BACK"
              ? "scheduled"
              : "neutral")
      }
    >
      {overdue ? (
        <>
          <Clock3 size={13} /> Overdue
        </>
      ) : (
        statusLabels[lead.status]
      )}
    </span>
  );
}
export default function LeadQueue({
  leads,
  selected,
  select,
  now,
  filter,
  setFilter,
  search,
  setSearch,
}: {
  leads: Lead[];
  selected: string | null;
  select: (id: string) => void;
  now: number;
  filter: Filter;
  setFilter: (v: Filter) => void;
  search: string;
  setSearch: (v: string) => void;
}) {
  const titles: Record<Filter, string> = {
    queue: "Priority queue",
    all: "All leads",
    scheduled: "Scheduled callbacks",
    excluded: "Do not contact",
  };
  const list = leads.filter(
    (l) =>
      (filter === "all" ||
        (filter === "queue" && l.rank !== null) ||
        (filter === "scheduled" &&
          !excluded(l) &&
          l.follow_up_at &&
          new Date(l.follow_up_at).getTime() > now) ||
        (filter === "excluded" && excluded(l))) &&
      [l.name, l.masked_phone, l.source, statusLabels[l.status]]
        .join(" ")
        .toLowerCase()
        .includes(search.toLowerCase()),
  );
  return (
    <section className="queue panel" aria-label="Lead list">
      <div className="queue-heading">
        <div>
          <h2>
            {titles[filter]} <span className="count">{list.length}</span>
          </h2>
          <p>
            {filter === "queue"
              ? "Ordered by callback urgency and interest."
              : filter === "excluded"
                ? "Read-only records; never recommended."
                : filter === "scheduled"
                  ? "Future callbacks stay out of the active queue."
                  : "All leads and their current status."}
          </p>
        </div>
      </div>
      <div className="queue-toolbar">
        <div className="search">
          <Search size={17} />
          <input
            aria-label="Search leads"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search name, source…"
          />
          {search && (
            <button
              className="icon-btn"
              aria-label="Clear search"
              onClick={() => setSearch("")}
            >
              <X size={15} />
            </button>
          )}
        </div>
        <select
          aria-label="Filter leads"
          value={filter}
          onChange={(e) => setFilter(e.target.value as Filter)}
        >
          <option value="queue">Call next</option>
          <option value="all">All leads</option>
          <option value="scheduled">Scheduled</option>
          <option value="excluded">Excluded</option>
        </select>
      </div>
      <div className="table-scroll">
        <table>
          <thead>
            <tr>
              <th className="rank-cell">#</th>
              <th>Lead</th>
              <th>Loan / source</th>
              <th>Interest</th>
              <th>
                Status / follow-up <ArrowDown size={12} />
              </th>
              <th>
                <span className="sr-only">Open</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {list.map((lead) => (
              <tr
                key={lead.id}
                className={selected === lead.id ? "selected" : ""}
                onClick={() => select(lead.id)}
              >
                <td className="rank-cell">{lead.rank ?? "—"}</td>
                <td>
                  <button
                    className="lead-name"
                    onClick={(e) => {
                      e.stopPropagation();
                      select(lead.id);
                    }}
                    aria-pressed={selected === lead.id}
                  >
                    {lead.name}
                  </button>
                  <small>{lead.masked_phone}</small>
                </td>
                <td>
                  <span className="amount">{money(lead.loan_amount)}</span>
                  <small>{lead.source}</small>
                </td>
                <td>
                  <InterestPill value={lead.interest_level} />
                </td>
                <td>
                  <LeadStatus lead={lead} now={now} />
                  <small className="date-cell">
                    {lead.follow_up_at ? time(lead.follow_up_at) : "—"}
                  </small>
                </td>
                <td>
                  <ChevronRight size={16} className="row-arrow" />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {list.length === 0 && (
          <div className="empty">
            <CalendarClock size={30} />
            <h3>No matching leads</h3>
            <p>
              {search
                ? "Try a different name or source."
                : "There are no leads in this view."}
            </p>
            <button
              className="secondary"
              onClick={() => {
                setSearch("");
                setFilter("all");
              }}
            >
              View all leads
            </button>
          </div>
        )}
      </div>
      <div className="queue-footer">
        <span>
          {list.length} of {leads.length} leads
        </span>
        <span>All times in IST</span>
      </div>
    </section>
  );
}
