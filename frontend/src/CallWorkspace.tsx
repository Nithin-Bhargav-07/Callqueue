import { useEffect, useRef, useState } from "react";
import {
  AlertCircle,
  ArrowDown,
  Check,
  Clock3,
  FileText,
  History,
  Phone,
  ShieldAlert,
  Sparkles,
  X,
} from "lucide-react";
import { api, ApiError, errorMessage } from "./api";
import {
  excluded,
  isoDate,
  localDate,
  money,
  statusLabels,
  time,
  type CallLog,
  type Lead,
  type Outcome,
  type Interest,
  type SavePayload,
  type Suggestion,
} from "./types";
import { InterestPill, LeadStatus } from "./LeadQueue";

interface Draft {
  outcome: Outcome | "";
  notes: string;
  summary: string;
  interest: Interest | "";
  action: string;
  followup: string;
  optout: boolean;
  version: number;
  pending?: SavePayload;
}
const prefix = "callqueue-draft:";
const newDraft = (lead: Lead): Draft => ({
  outcome: "",
  notes: "",
  summary: "",
  interest: lead.interest_level ?? "",
  action: "",
  followup: "",
  optout: false,
  version: lead.version,
});
function restore(lead: Lead): Draft {
  try {
    const stored = sessionStorage.getItem(prefix + lead.id);
    return stored
      ? { ...newDraft(lead), ...JSON.parse(stored) }
      : newDraft(lead);
  } catch {
    return newDraft(lead);
  }
}
function persist(id: string, draft: Draft) {
  try {
    sessionStorage.setItem(prefix + id, JSON.stringify(draft));
  } catch {
    /* Storage may be unavailable. */
  }
}
export function clearDrafts() {
  try {
    Object.keys(sessionStorage)
      .filter((k) => k.startsWith(prefix))
      .forEach((k) => sessionStorage.removeItem(k));
  } catch {
    /* no-op */
  }
}
const outcomes: Outcome[] = [
  "ANSWERED",
  "NO_ANSWER",
  "CALL_BACK",
  "NOT_INTERESTED",
];

export default function CallWorkspace({
  lead,
  now,
  mode,
  refresh,
}: {
  lead: Lead;
  now: number;
  mode: string;
  refresh: () => Promise<void>;
}) {
  const [draft, setDraft] = useState<Draft>(() => restore(lead));
  const [tab, setTab] = useState<"log" | "history">("log");
  const [history, setHistory] = useState<CallLog[]>([]),
    [historyError, setHistoryError] = useState(""),
    [historyLoading, setHistoryLoading] = useState(true);
  const [suggestion, setSuggestion] = useState<Suggestion | null>(null),
    [aiError, setAiError] = useState(""),
    [aiBusy, setAiBusy] = useState(false);
  const [saveBusy, setSaveBusy] = useState(false),
    [error, setError] = useState(""),
    [success, setSuccess] = useState("");
  const [simulate, setSimulate] = useState(false),
    [review, setReview] = useState(false);
  const noteSnapshot = useRef({ notes: draft.notes, outcome: draft.outcome });
  const inFlight = useRef(false),
    saving = useRef(false);
  const suggestionRef = useRef<HTMLDivElement>(null),
    reviewRef = useRef<HTMLDivElement>(null);
  const aiErrorRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (suggestion) suggestionRef.current?.scrollIntoView({ block: "nearest" });
  }, [suggestion]);
  useEffect(() => {
    if (review) reviewRef.current?.scrollIntoView({ block: "nearest" });
  }, [review]);
  useEffect(() => {
    if (aiError) aiErrorRef.current?.scrollIntoView({ block: "nearest" });
  }, [aiError]);
  const pending = draft.pending;
  const blocked = excluded(lead);
  const stale = lead.version !== draft.version && !pending;
  const disabled = saveBusy || !!pending || blocked;
  const isExcluded = draft.optout || draft.outcome === "NOT_INTERESTED";
  const possibleContradiction =
    draft.outcome === "NO_ANSWER" &&
    /\b(not interested|customer (?:said|asked|requested|wants)|spoke (?:to|with))\b/i.test(
      draft.notes,
    );
  function update(patch: Partial<Draft>) {
    setDraft((d) => {
      const next = { ...d, ...patch };
      persist(lead.id, next);
      return next;
    });
  }
  useEffect(() => {
    noteSnapshot.current = { notes: draft.notes, outcome: draft.outcome };
  }, [draft.notes, draft.outcome]);
  useEffect(() => {
    let live = true;
    setHistoryLoading(true);
    setHistoryError("");
    api<{ calls: CallLog[] }>(`/leads/${lead.id}/calls`)
      .then((r) => {
        if (live) setHistory(r.calls);
      })
      .catch((e) => {
        if (live) setHistoryError(errorMessage(e));
      })
      .finally(() => {
        if (live) setHistoryLoading(false);
      });
    return () => {
      live = false;
    };
  }, [lead.id, lead.version]);
  function changeNotes(notes: string) {
    noteSnapshot.current = { notes, outcome: draft.outcome };
    update({ notes });
    setSuggestion(null);
    setAiError("");
    setSuccess("");
  }
  function changeOutcome(outcome: Outcome) {
    noteSnapshot.current = { notes: draft.notes, outcome };
    update({
      outcome,
      ...(outcome === "NOT_INTERESTED" ? { followup: "" } : {}),
    });
    setSuggestion(null);
    setAiError("");
  }
  async function generate() {
    if (inFlight.current || !draft.notes.trim() || !draft.outcome) return;
    inFlight.current = true;
    setAiBusy(true);
    setAiError("");
    setSuggestion(null);
    const snap = { notes: draft.notes, outcome: draft.outcome };
    try {
      const result = await api<Suggestion>("/ai/suggestions", {
        ...snap,
        simulate_failure: simulate,
      });
      if (
        noteSnapshot.current.notes === snap.notes &&
        noteSnapshot.current.outcome === snap.outcome
      )
        setSuggestion(result);
      else
        setAiError(
          "Notes changed during generation. Generate a fresh suggestion.",
        );
    } catch (e) {
      setAiError(errorMessage(e));
    } finally {
      inFlight.current = false;
      setAiBusy(false);
    }
  }
  function apply() {
    if (!suggestion) return;
    update({
      summary: suggestion.summary,
      interest: suggestion.interest_level ?? draft.interest,
      action: suggestion.suggested_action ?? draft.action,
      followup:
        !isExcluded && suggestion.follow_up_at
          ? localDate(suggestion.follow_up_at)
          : draft.followup,
    });
    setReview(true);
    setSuggestion(null);
    setAiError("");
  }
  async function save() {
    if (saving.current || (blocked && !pending) || (!pending && !draft.outcome))
      return;
    if (stale) {
      setError("This lead changed. Review the latest details before saving.");
      return;
    }
    if (
      !pending &&
      !isExcluded &&
      draft.followup &&
      new Date(isoDate(draft.followup)!).getTime() <= Date.now()
    ) {
      setError("Select a future follow-up time.");
      return;
    }
    const payload: SavePayload = pending ?? {
      request_id: crypto.randomUUID(),
      version: draft.version,
      outcome: draft.outcome as Outcome,
      raw_notes: draft.notes.trim(),
      confirmed_summary: draft.summary.trim() || null,
      confirmed_interest: draft.interest || null,
      confirmed_action: draft.action.trim() || null,
      follow_up_at: isExcluded ? null : isoDate(draft.followup),
      do_not_contact: draft.optout,
    };
    update({ pending: payload });
    saving.current = true;
    setSaveBusy(true);
    setError("");
    setSuccess("");
    try {
      const result = await api<{
        call_id: string;
        version: number;
        duplicate: boolean;
      }>(`/leads/${lead.id}/calls`, payload);
      const clean = newDraft({
        ...lead,
        version: result.version,
        interest_level: isExcluded
          ? "COLD"
          : draft.interest || lead.interest_level,
      });
      setDraft(clean);
      try {
        sessionStorage.removeItem(prefix + lead.id);
      } catch {
        /* no-op */
      }
      setSuccess(
        result.duplicate
          ? "Previous save confirmed. No duplicate record created."
          : "Call saved. The queue has been updated.",
      );
      setSuggestion(null);
      setAiError("");
      setReview(false);
      noteSnapshot.current = { notes: "", outcome: "" };
      try {
        await refresh();
      } catch {
        setError(
          "Call saved, but refresh failed. Use the refresh button to reload the queue.",
        );
      }
    } catch (e) {
      if (
        e instanceof ApiError &&
        e.status >= 400 &&
        e.status < 500 &&
        e.status !== 429
      ) {
        update({ pending: undefined });
        setError(e.message);
        if (e.status === 409) await refresh().catch(() => {});
      } else
        setError(
          "Save could not be confirmed. Your notes are kept. Retry the exact same request to avoid duplicates.",
        );
    } finally {
      saving.current = false;
      setSaveBusy(false);
    }
  }
  return (
    <section className="workspace panel" aria-label="Selected lead workspace">
      <div className="lead-header">
        <div className="avatar">
          {lead.name
            .split(" ")
            .map((w) => w[0])
            .slice(0, 2)
            .join("")}
        </div>
        <div className="lead-identity">
          <h2>{lead.name}</h2>
          <p>
            {lead.masked_phone} <span>·</span> {lead.source}
          </p>
        </div>
        <InterestPill value={lead.interest_level} />
      </div>
      <div className="lead-facts">
        <div>
          <span>Loan amount</span>
          <strong>{money(lead.loan_amount)}</strong>
        </div>
        <div>
          <span>Current status</span>
          <LeadStatus lead={lead} now={now} />
        </div>
      </div>
      <div
        className={
          "priority-note " +
          (blocked ? "stop" : lead.rank === 1 ? "priority-first" : "")
        }
      >
        <div className="priority-symbol">
          {blocked ? (
            <ShieldAlert size={17} />
          ) : lead.rank !== null ? (
            <ArrowDown size={17} />
          ) : (
            <Clock3 size={17} />
          )}
        </div>
        <div>
          <strong>
            {blocked
              ? "Do not contact"
              : lead.rank !== null
                ? `Priority #${lead.rank}`
                : "Scheduled"}
          </strong>
          <p>
            {lead.priority_reason}
            {lead.follow_up_at && " · " + time(lead.follow_up_at)}
          </p>
        </div>
      </div>
      <nav className="workspace-tabs" aria-label="Lead workspace tabs">
        <button
          className={tab === "log" ? "active" : ""}
          onClick={() => setTab("log")}
        >
          <Phone size={15} /> Log call
        </button>
        <button
          className={tab === "history" ? "active" : ""}
          onClick={() => setTab("history")}
        >
          <History size={15} /> Call history <span>{history.length}</span>
        </button>
      </nav>
      {tab === "history" ? (
        <div className="workspace-content history">
          {historyLoading ? (
            <p className="muted-text">Loading history…</p>
          ) : historyError ? (
            <div role="alert" className="notice error">
              {historyError}
            </div>
          ) : !history.length ? (
            <div className="empty">
              <FileText size={27} />
              <h3>No call history yet</h3>
              <p>Saved calls will appear here.</p>
            </div>
          ) : (
            history.map((call) => (
              <article key={call.id} className="history-entry">
                <div>
                  <strong>{statusLabels[call.outcome]}</strong>
                  <time>{time(call.created_at)}</time>
                </div>
                <p>{call.raw_notes || "No notes recorded."}</p>
                {call.confirmed_summary &&
                  call.confirmed_summary !== call.raw_notes && (
                    <small>Summary: {call.confirmed_summary}</small>
                  )}
                {call.confirmed_action && (
                  <small>Next action: {call.confirmed_action}</small>
                )}
                {call.follow_up_at && (
                  <small>Follow-up: {time(call.follow_up_at)}</small>
                )}
              </article>
            ))
          )}
        </div>
      ) : (
        <div className="workspace-content">
          {success && (
            <div className="notice success" role="status">
              <Check size={16} />
              {success}
            </div>
          )}
          {blocked && !pending ? (
            <div className="notice stop">
              <ShieldAlert size={17} /> This lead is excluded. Its call history
              is read-only.
            </div>
          ) : (
            <>
              {stale && (
                <div className="notice warning">
                  <AlertCircle size={16} />
                  <div>
                    Lead details changed. Check the latest status and confirm
                    your draft.
                    <button
                      className="text-button"
                      onClick={() => {
                        update({ version: lead.version });
                        setError("");
                      }}
                    >
                      Use latest version
                    </button>
                  </div>
                </div>
              )}
              <label>Call outcome</label>
              <div className="outcomes">
                {outcomes.map((o) => (
                  <button
                    key={o}
                    aria-pressed={draft.outcome === o}
                    className={
                      "outcome " + (draft.outcome === o ? "active" : "")
                    }
                    disabled={disabled}
                    onClick={() => changeOutcome(o)}
                  >
                    {statusLabels[o]}
                  </button>
                ))}
              </div>
              <div className="label-row">
                <label htmlFor="notes">Call notes</label>
                <span>{draft.notes.length}/2000</span>
              </div>
              <textarea
                id="notes"
                value={draft.notes}
                maxLength={2000}
                disabled={disabled}
                onChange={(e) => changeNotes(e.target.value)}
                placeholder="What did the customer say? Include any promised callback."
                rows={4}
              />
              {possibleContradiction && (
                <p className="notice warning" role="status">
                  These notes may describe a conversation. Check that “No
                  answer” is the intended outcome before saving.
                </p>
              )}
              <div className="ai-toolbar">
                <button
                  className="ai-button"
                  disabled={
                    disabled || aiBusy || !draft.notes.trim() || !draft.outcome
                  }
                  onClick={generate}
                >
                  <Sparkles size={16} />
                  {aiBusy
                    ? "Generating…"
                    : "Suggest with " +
                      (mode === "mock" ? "mock AI" : "Gemini")}
                </button>
              </div>
              {mode === "mock" && (
                <details className="test-controls">
                  <summary>AI test controls</summary>
                  <label className="simulate">
                    <input
                      type="checkbox"
                      checked={simulate}
                      onChange={(e) => setSimulate(e.target.checked)}
                      disabled={disabled || aiBusy}
                    />{" "}
                    Simulate API failure
                  </label>
                </details>
              )}
              {aiError && (
                <div ref={aiErrorRef} className="notice warning" role="alert">
                  <AlertCircle size={16} />
                  {aiError}
                </div>
              )}
              {suggestion && (
                <div ref={suggestionRef} className="suggestion">
                  <div className="suggestion-top">
                    <div>
                      <Sparkles size={16} /> <strong>Review suggestion</strong>
                    </div>
                    <button
                      className="icon-btn"
                      onClick={() => setSuggestion(null)}
                      aria-label="Dismiss AI suggestion"
                    >
                      <X size={15} />
                    </button>
                  </div>
                  <p>{suggestion.summary}</p>
                  <InterestPill value={suggestion.interest_level} />
                  {suggestion.suggested_action && (
                    <p>{suggestion.suggested_action}</p>
                  )}
                  {suggestion.follow_up_at ? (
                    <small>
                      Suggested callback: {time(suggestion.follow_up_at)}
                    </small>
                  ) : (
                    <small>No confirmed callback time extracted.</small>
                  )}
                  <button
                    className="secondary apply"
                    onClick={apply}
                    disabled={disabled}
                  >
                    Apply to editable fields <ArrowDown size={15} />
                  </button>
                </div>
              )}
              <div className="divider" />
              <div className="label-row">
                <label>Confirmed details</label>
                <button
                  className="text-button"
                  onClick={() => setReview(!review)}
                >
                  {review ? "Hide summary & action" : "Edit summary & action"}
                </button>
              </div>
              {review && (
                <div ref={reviewRef} className="review-fields">
                  <label htmlFor="summary">Summary</label>
                  <input
                    id="summary"
                    maxLength={240}
                    value={draft.summary}
                    disabled={disabled}
                    onChange={(e) => update({ summary: e.target.value })}
                  />
                  <label htmlFor="action">Next action</label>
                  <input
                    id="action"
                    maxLength={240}
                    value={draft.action}
                    disabled={disabled}
                    onChange={(e) => update({ action: e.target.value })}
                  />
                </div>
              )}
              <div className="field-row">
                <div>
                  <label htmlFor="interest">Interest</label>
                  <select
                    id="interest"
                    value={isExcluded ? "COLD" : draft.interest}
                    disabled={disabled || isExcluded}
                    onChange={(e) =>
                      update({ interest: e.target.value as Interest | "" })
                    }
                  >
                    <option value="">Unknown / unchanged</option>
                    <option value="HOT">Hot</option>
                    <option value="WARM">Warm</option>
                    <option value="COLD">Cold</option>
                  </select>
                </div>
                <div>
                  <label htmlFor="followup">
                    Follow-up <span>(IST)</span>
                  </label>
                  <input
                    id="followup"
                    type="datetime-local"
                    value={isExcluded ? "" : draft.followup}
                    disabled={disabled || isExcluded}
                    onChange={(e) => update({ followup: e.target.value })}
                  />
                </div>
              </div>
              {draft.outcome === "CALL_BACK" &&
                !draft.followup &&
                !isExcluded && (
                  <p className="hint">
                    No time agreed? Leave blank; this lead needs arranging.
                  </p>
                )}
              <label className="optout">
                <input
                  type="checkbox"
                  disabled={disabled}
                  checked={draft.optout}
                  onChange={(e) =>
                    update({
                      optout: e.target.checked,
                      ...(e.target.checked ? { followup: "" } : {}),
                    })
                  }
                />{" "}
                Customer requested no further contact
              </label>
              {error && (
                <div className="notice error" role="alert">
                  <AlertCircle size={16} />
                  {error}
                </div>
              )}
            </>
          )}
        </div>
      )}
      {tab === "log" && (!blocked || pending) && (
        <div className="workspace-actions">
          <button
            className="primary save-button"
            disabled={saveBusy || (!pending && (!draft.outcome || stale))}
            onClick={save}
          >
            {saveBusy
              ? "Saving…"
              : pending
                ? "Retry previous save"
                : "Save call"}
            <Check size={17} />
          </button>
          <p className="save-hint">
            {draft.outcome
              ? "AI is optional. Only confirmed details are saved."
              : "Select an outcome to log a call."}
          </p>
        </div>
      )}
    </section>
  );
}
