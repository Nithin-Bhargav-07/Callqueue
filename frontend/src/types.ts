export type Interest = "HOT" | "WARM" | "COLD";
export type Outcome = "ANSWERED" | "NO_ANSWER" | "CALL_BACK" | "NOT_INTERESTED";
export type Status = Outcome | "NEW" | "OPTED_OUT";
export interface Lead {
  id: string;
  name: string;
  masked_phone: string;
  loan_amount: number;
  source: string;
  status: Status;
  interest_level: Interest | null;
  follow_up_at: string | null;
  do_not_contact: boolean;
  last_contacted_at: string | null;
  version: number;
  rank: number | null;
  priority_reason: string;
}
export interface CallLog {
  id: string;
  outcome: Outcome;
  raw_notes: string;
  confirmed_summary: string | null;
  confirmed_interest: Interest | null;
  confirmed_action: string | null;
  follow_up_at: string | null;
  do_not_contact: boolean;
  created_at: string;
}
export interface Suggestion {
  summary: string;
  interest_level: Interest | null;
  suggested_action: string | null;
  follow_up_at: string | null;
  follow_up_evidence: string | null;
  source: "mock" | "gemini";
}
export interface SavePayload {
  request_id: string;
  version: number;
  outcome: Outcome;
  raw_notes: string;
  confirmed_summary: string | null;
  confirmed_interest: Interest | null;
  confirmed_action: string | null;
  follow_up_at: string | null;
  do_not_contact: boolean;
}
export const statusLabels: Record<Status, string> = {
  NEW: "New",
  ANSWERED: "Answered",
  NO_ANSWER: "No answer",
  CALL_BACK: "Call back",
  NOT_INTERESTED: "Not interested",
  OPTED_OUT: "Opted out",
};
export const excluded = (lead: Lead) =>
  lead.do_not_contact || ["NOT_INTERESTED", "OPTED_OUT"].includes(lead.status);
export const money = (amount: number) =>
  new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 0,
  }).format(amount);
export const time = (value: string | null) =>
  value
    ? new Intl.DateTimeFormat("en-IN", {
        timeZone: "Asia/Kolkata",
        day: "numeric",
        month: "short",
        hour: "numeric",
        minute: "2-digit",
      }).format(new Date(value))
    : "—";
export function localDate(value: string | null): string {
  if (!value) return "";
  const p = Object.fromEntries(
    new Intl.DateTimeFormat("en-CA", {
      timeZone: "Asia/Kolkata",
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
      hourCycle: "h23",
    })
      .formatToParts(new Date(value))
      .map((x) => [x.type, x.value]),
  );
  return `${p.year}-${p.month}-${p.day}T${p.hour}:${p.minute}`;
}
export const isoDate = (value: string) =>
  value ? new Date(value + ":00+05:30").toISOString() : null;
