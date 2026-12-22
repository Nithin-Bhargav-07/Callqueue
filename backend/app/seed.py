from datetime import timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select

from .models import CallLog, Lead, uid, utcnow

NAMES = [
    "Arun Kumar",
    "Priya Sharma",
    "Rahul Reddy",
    "Divya Nair",
    "Vikram Rao",
    "Meera Iyer",
    "Sanjay Patel",
    "Ananya Das",
    "Karthik Raj",
    "Neha Gupta",
    "Rohan Singh",
    "Lakshmi Menon",
    "Aditya Bose",
    "Sneha Reddy",
    "Amit Shah",
    "Isha Kapoor",
    "Naveen Kumar",
    "Pooja Sinha",
    "Deepak Jain",
    "Kavya Rao",
    "Manoj Verma",
    "Asha Pillai",
    "Varun Roy",
    "Nisha Joseph",
    "Siddharth Sen",
    "Riya Mehta",
    "Ajay Nair",
    "Swathi Raj",
    "Vishal Das",
    "Tanya Singh",
    "Mohan Prasad",
    "Revathi Kumar",
]
SOURCES = ["Website", "Referral", "Partner", "Campaign", "Branch"]
IST = ZoneInfo("Asia/Kolkata")

# Fictional scenarios with the level of detail a caller would actually record.
CALLBACK_NOTES = [
    "Needs a personal loan for home repairs. Asked about EMI and processing fee; was in a meeting.",
    "Comparing personal loan offers from two banks. Wants to review repayment tenure before deciding.",
    "Needs funds for business inventory. Asked whether income documents are required.",
    "Wants a smaller loan than initially requested. Asked to discuss a revised amount when free.",
]
HOT_NOTES = [
    "Interested in a 24-month personal loan; asked for EMI estimate and processing fee.",
    "Needs funds for home renovation. Asked for eligibility requirements and expected processing time.",
    "Wants to compare fixed and variable repayment options. Ready to discuss documents.",
    "Education expense coming up; requested a list of documents for a loan application.",
    "Asked whether early repayment is allowed and if there is a foreclosure fee.",
    "Interested in a business loan for equipment; asked about tenure and eligibility.",
    "Needs funds soon for a planned expense, wants the process explained before proceeding.",
]
WARM_NOTES = [
    "Spoke briefly. Wants to compare interest rates with existing bank before deciding.",
    "Interested but concerned about monthly EMI; requested a lower repayment amount.",
    "Needs to discuss the loan with family before committing. No callback time agreed.",
    "Considering a smaller amount. Asked about minimum loan size and tenure.",
    "Timing uncertain until next month; wants information rather than an application.",
    "Asked about required income proof. Will review documents and decide later.",
]
DECLINE_NOTES = [
    "Already arranged funds through another lender; no longer needs a loan.",
    "Loan requirement cancelled. Asked not to receive follow-up calls.",
    "Not looking to take on additional debt. Declined the offer.",
]


def working_day(reference, step):
    day = reference.astimezone(IST).replace(hour=0, minute=0, second=0, microsecond=0)
    day += timedelta(days=step)
    while day.weekday() >= 5:
        day += timedelta(days=step)
    return day


def seed(db):
    if db.scalar(select(Lead.id).limit(1)):
        return
    now = utcnow()
    previous = working_day(now, -1)
    prior_contact_day = working_day(previous, -1)
    next_day = working_day(now, 1)
    for i, name in enumerate(NAMES):
        status, interest, followup, excluded = "NEW", None, None, False
        notes = ""
        if i < 4:
            status, interest = "CALL_BACK", "HOT" if i % 2 == 0 else "WARM"
            followup = previous + timedelta(hours=[10, 12, 14, 16][i], minutes=30)
            notes = CALLBACK_NOTES[i]
        elif i < 11:
            status, interest = "ANSWERED", "HOT"
            notes = HOT_NOTES[i - 4]
        elif i < 17:
            status, interest = "ANSWERED", "WARM"
            notes = WARM_NOTES[i - 11]
        elif i < 21:
            status, interest = "CALL_BACK", "WARM"
            followup = next_day + timedelta(hours=10 + 2 * (i - 17), minutes=30)
            notes = CALLBACK_NOTES[i - 17]
        elif i < 24:
            status = "NO_ANSWER"
            notes = [
                "Phone rang, no answer.",
                "Call went to voicemail. No message left.",
                "Line was busy; no discussion took place.",
            ][i - 21]
        elif i < 27:
            status, interest, excluded = "NOT_INTERESTED", "COLD", True
            notes = DECLINE_NOTES[i - 24]
        elif i == 27:
            status, interest, excluded = "OPTED_OUT", "COLD", True
            notes = "Customer asked to be removed from all future loan-related calls."
        if followup:
            notes += (
                f" Callback agreed for {followup.astimezone(IST):%d %b, %I:%M %p} IST."
            )
        contacted = (
            prior_contact_day + timedelta(hours=11, minutes=i * 11) if notes else None
        )
        lead = Lead(
            id=uid(),
            name=name,
            masked_phone=f"XXXXXX{4200 + i:04d}",
            loan_amount=100000 + (i * 75000) % 650000,
            source=SOURCES[i % len(SOURCES)],
            status=status,
            interest_level=interest,
            follow_up_at=followup,
            do_not_contact=excluded,
            last_contacted_at=contacted,
            created_at=prior_contact_day - timedelta(days=1, minutes=30 - i),
            updated_at=now,
            version=1,
        )
        db.add(lead)
        db.flush()
        if notes:
            if i < 6:
                db.add(
                    CallLog(
                        lead_id=lead.id,
                        request_id=uid(),
                        payload_hash="seed",
                        result_version=1,
                        outcome="NO_ANSWER",
                        raw_notes="Initial enquiry follow-up call rang out; customer did not answer.",
                        confirmed_summary="First contact attempt unanswered.",
                        confirmed_action="Retry contact",
                        created_at=contacted - timedelta(hours=2),
                    )
                )
            db.add(
                CallLog(
                    lead_id=lead.id,
                    request_id=uid(),
                    payload_hash="seed",
                    result_version=1,
                    outcome="NOT_INTERESTED" if excluded else status,
                    raw_notes=notes,
                    confirmed_summary=notes,
                    confirmed_interest=interest,
                    confirmed_action="No further contact"
                    if excluded
                    else "Call at agreed time"
                    if followup
                    else "Review before follow-up",
                    follow_up_at=followup,
                    do_not_contact=excluded,
                    created_at=lead.last_contacted_at,
                )
            )
