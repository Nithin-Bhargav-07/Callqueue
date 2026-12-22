from datetime import UTC, datetime

from .models import as_utc


def priority(lead, now):
    due = as_utc(lead.follow_up_at)
    if lead.do_not_contact or lead.status in {"NOT_INTERESTED", "OPTED_OUT"}:
        return None, "Do not contact"
    if due and due > now:
        return None, "Future callback scheduled"
    if due:
        return 0, "Promised callback is due or overdue"
    if lead.status == "CALL_BACK":
        return 1, "Callback requested; time not confirmed"
    return {
        "HOT": (2, "Confirmed strong interest"),
        "WARM": (3, "Confirmed moderate interest"),
    }.get(lead.interest_level, (4, "Eligible lead; no urgent follow-up"))


def ranked(leads, now):
    earliest = datetime.min.replace(tzinfo=UTC)
    eligible = [(lead, *priority(lead, now)) for lead in leads]
    eligible = [entry for entry in eligible if entry[1] is not None]
    eligible.sort(
        key=lambda e: (
            e[1],
            as_utc(e[0].follow_up_at)
            if e[1] == 0
            else as_utc(e[0].last_contacted_at) or earliest,
            as_utc(e[0].created_at),
            e[0].id,
        )
    )
    return {lead.id: (i + 1, reason) for i, (lead, _, reason) in enumerate(eligible)}
