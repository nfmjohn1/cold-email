"""JAM cold-email sequence definitions for the 3 target audiences.

Each source campaign maps to a new campaign with a 3-email sequence (4 calendar
days between sends). Subject line is plain text, body is SmartLead-style HTML
with {{first_name}} and {{company_name}} merge tags.
"""
from __future__ import annotations

import os


def _env_int(name: str, default: int = 0) -> int:
    value = os.getenv(name, "").strip()
    if not value:
        return default
    try:
        return int(value)
    except ValueError as exc:
        raise ValueError(f"{name} must be an integer campaign id") from exc


def _signature_html() -> str:
    name = os.getenv("SENDER_NAME", "Your Name")
    title = os.getenv("SENDER_TITLE", "Your Title")
    company = os.getenv("SENDER_COMPANY", "Your Company")
    phone = os.getenv("SENDER_PHONE", "")
    website_url = os.getenv("SENDER_WEBSITE_URL", "")
    website_label = os.getenv("SENDER_WEBSITE_LABEL", website_url)
    calendar_url = os.getenv("SENDER_CALENDAR_URL", "")
    calendar_label = os.getenv("SENDER_CALENDAR_LABEL", "Book a Time on My Calendar")

    lines = ["Best,", name, f"{title}, {company}"]
    if phone:
        lines.append(phone)
    if website_url:
        lines.append(f'<a href="{website_url}">{website_label}</a>')

    signature = "<p>" + "<br>".join(lines) + "</p>"
    if calendar_url:
        signature += f'<p><a href="{calendar_url}">{calendar_label}</a></p>'
    signature += (
        '<p style="font-size:11px;color:#888;margin-top:16px;">'
        '<a href="{{unsubscribe}}" style="color:#888;">Unsubscribe</a></p>'
    )
    return signature


def _body(*paragraphs: str) -> str:
    """Wrap each paragraph in <p>…</p> and append the standard signature."""
    return "".join(f"<p>{p}</p>" for p in paragraphs) + _signature_html()


# Email 3 is identical text across all three audiences (per latest spec).
EMAIL_3_SUBJECT = "yes or no"
EMAIL_3_BODY = _body(
    "Hi {{first_name}},",
    "Final follow-up: Would a free 15-minute audit of your current hiring process at {{company_name}} be useful?",
    "Most owners we work with get 10+ hrs/week back + find some of their best employees using our JAM (Job Audit Monitoring) System.",
    "If now's not the time, no worries.",
    "I'll circle back later.",
)


# ---------- Apollo cold sequence (HVAC owners, no vendor-partner anchor) ----------
# Used by setup_apollo_campaign.py against an existing target campaign. Not
# iterated by duplicate.py.
APOLLO_SEQUENCE = [
    {
        "step": 1,
        "delay_days": 0,
        "variants": [
            {
                "label": "A",
                "subject": "{{first_name}} <> Paul",
                "body": _body(
                    "Hi {{first_name}},",
                    "{{personalized_opener}}",
                    "I'm Paul, the president of Hire Dimensions.",
                    "After 30+ years recruiting service techs for hundreds of HVAC shops, we just launched our AI HVAC Hiring Scorecard System. It auto-grades every applicant on resume, cover letter, and 5 video interview answers.",
                    "Hiring is faster and simpler. You only review the pass-flagged candidates, not 200 resumes.",
                    "Open to a 15-min look at how it'd handle your applicant pile?",
                ),
            },
        ],
    },
    {
        "step": 2,
        "delay_days": 4,
        "variants": [
            {
                "label": "A",
                "subject": "10 hours back",
                "body": _body(
                    "Hi {{first_name}},",
                    "Quick story: one of our HVAC clients was buried under hundreds of service tech applicants. He hated reviewing resumes. But didn't know how to stop.",
                    "After plugging in our AI HVAC Hiring Scorecard System, he got 10 hrs/week back and hired the best tech he'd ever had.",
                    "It's the same recruiting process we've used at hundreds of HVAC shops over the last 30+ years.",
                    "Worth a 15-min look at your applicant pile?",
                ),
            },
        ],
    },
    {
        "step": 3,
        "delay_days": 9,
        "variants": [
            {
                "label": "A",
                "subject": "yes or no",
                "body": _body(
                    "Hi {{first_name}},",
                    "Final follow-up: would a 15-min walkthrough of our AI HVAC Hiring Scorecard System be useful?",
                    "If now's not the time, no worries. I'll circle back next quarter.",
                ),
            },
        ],
    },
]


SEQUENCES = {
    "service_nation": {
        "source_id": _env_int("SERVICE_NATION_SOURCE_ID"),
        "new_name": "HD_ServiceNation_JAM_May2026",
        "audience": "Service Nation",
        "emails": [
            {
                "step": 1,
                "delay_days": 0,
                "variants": [
                    {
                        "label": "A",
                        "subject": "vendor partner intro",
                        "body": _body(
                            "Hi {{first_name}},",
                            "We're a vendor partner with Service Nation, and the #1 question we get from members is \"how do I stop wasting time on bad hires?\"",
                            "Hire Dimensions built an automated scorecard system that grades every applicant's resume, cover letter, and video interview answers (backed by 30 years of trades recruiting knowledge).",
                            "Most owners we work with get 10+ hrs/week back + find some of their best employees using our JAM (Job Audit Monitoring) System.",
                            "Worth setting up a free JAM audit on your current hiring process at {{company_name}}?",
                        ),
                    },
                    {
                        "label": "B",
                        "subject": "Hiring service techs",
                        "body": _body(
                            "Hi {{first_name}},",
                            "Sifting through 200 resumes to find 3 worth interviewing?",
                            "That's the part most HVAC and Plumbing company owners hate…",
                            "As a Service Nation vendor partner, we built an automated scorecard that reads every resume, cover letter, and 5 video interview answers, then surfaces the top 5% automatically.",
                            "Most owners we work with get 10+ hrs/week back + find some of their best employees using our JAM (Job Audit Monitoring) System.",
                            "Worth setting up a free JAM audit on your current hiring process at {{company_name}}?",
                        ),
                    },
                ],
            },
            {
                "step": 2,
                "delay_days": 4,
                "variants": [
                    {
                        "label": "A",
                        "subject": "10 hours back",
                        "body": _body(
                            "Hi {{first_name}},",
                            "One of our HVAC clients was buried under hundreds of service tech applicants.",
                            "After plugging in our hiring scorecard, they got 10 hrs/week back, and hired the best tech they've ever had.",
                            "Most owners we work with get 10+ hrs/week back + find some of their best employees using our JAM (Job Audit Monitoring) System.",
                            "Worth setting up a free JAM audit on your current hiring process at {{company_name}}?",
                        ),
                    },
                    {
                        "label": "B",
                        "subject": "Question for you",
                        "body": _body(
                            "Hi {{first_name}},",
                            "A fellow HVAC operator told me last month: \"This is the best service tech I've ever hired.\"",
                            "What changed: instead of reading resumes for hours, our hiring scorecard auto-ranks applicants on resume + cover letter + 5 video answers.",
                            "They only had to review the top 10 and found a ringer.",
                            "Most owners we work with get 10+ hrs/week back + find some of their best employees using our JAM (Job Audit Monitoring) System.",
                            "Worth setting up a free JAM audit on your current hiring process at {{company_name}}?",
                        ),
                    },
                ],
            },
            {
                "step": 3,
                "delay_days": 4,
                "variants": [
                    {"label": "A", "subject": EMAIL_3_SUBJECT, "body": EMAIL_3_BODY},
                ],
            },
        ],
    },
    "carrier": {
        "source_id": _env_int("CARRIER_SOURCE_ID"),
        "new_name": "HD_Carrier_JAM_May2026",
        "audience": "Carrier",
        "emails": [
            {
                "step": 1,
                "delay_days": 0,
                "variants": [
                    {
                        "label": "A",
                        "subject": "From a Carrier vendor partner",
                        "body": _body(
                            "Hi {{first_name}},",
                            "Hire Dimensions is a Carrier vendor partner.",
                            "And across the HVAC and Plumbing shops we work with, the #1 time-suck is sorting through service tech applicants.",
                            "Our scorecard system auto-grades every resume, cover letter, and 5 video interview answers, surfacing the top candidates without you reading a single one.",
                            "Open to seeing what your funnel at {{company_name}} would look like with this in place?",
                        ),
                    },
                    {
                        "label": "B",
                        "subject": "hiring the wrong techs",
                        "body": _body(
                            "Hi {{first_name}},",
                            "Most HVAC owners we work with say the same thing: they're losing 10+ hrs/week to hiring and still ending up with the wrong techs.",
                            "We're a Carrier vendor partner.",
                            "Our AI scorecard reviews every applicant's materials and ranks them, while the owners review only the top 5%.",
                            "Open to seeing what your funnel at {{company_name}} would look like with this in place?",
                        ),
                    },
                ],
            },
            {
                "step": 2,
                "delay_days": 4,
                "variants": [
                    {
                        "label": "A",
                        "subject": "10 hours back",
                        "body": _body(
                            "Hi {{first_name}},",
                            "One HVAC operator we worked with had hundreds of service tech applicants stacked up.",
                            "Plugging in our scorecard cut review time by 10 hrs/week, and they hired the best tech of their career.",
                            "Worth seeing how it'd handle the applicant pile at {{company_name}}?",
                        ),
                    },
                ],
            },
            {
                "step": 3,
                "delay_days": 4,
                "variants": [
                    {"label": "A", "subject": EMAIL_3_SUBJECT, "body": EMAIL_3_BODY},
                ],
            },
        ],
    },
    "certain_path": {
        "source_id": _env_int("CERTAIN_PATH_SOURCE_ID"),
        "new_name": "HD_CertainPath_JAM_May2026",
        "audience": "Certain Path",
        "emails": [
            {
                "step": 1,
                "delay_days": 0,
                "variants": [
                    {
                        "label": "A",
                        "subject": "certain path partner intro",
                        "body": _body(
                            "Hi {{first_name}},",
                            "Hire Dimensions is a Certain Path vendor partner.",
                            "The pattern we see across CP members: scaling labor is the #1 bottleneck, and the hiring funnel is where it falls apart.",
                            "Our JAM (Job Audit Monitoring) System auto-ranks every applicant on resume, cover letter, and 5 video answers.",
                            "Owners stop reading; they just interview the top 10%.",
                            "Worth seeing how it'd handle the applicant pile at {{company_name}}?",
                        ),
                    },
                ],
            },
            {
                "step": 2,
                "delay_days": 4,
                "variants": [
                    {
                        "label": "A",
                        "subject": "best hire they've made",
                        "body": _body(
                            "Hi {{first_name}},",
                            "Quick story: one of our HVAC clients was drowning in applicants. Sound familiar?",
                            "After plugging in our JAM (Job Audit Monitoring) System, they got 10 hrs/week back and hired the best tech of their career.",
                            "Want to see what it'd surface in the applicant pool at {{company_name}}?",
                        ),
                    },
                ],
            },
            {
                "step": 3,
                "delay_days": 4,
                "variants": [
                    {"label": "A", "subject": EMAIL_3_SUBJECT, "body": EMAIL_3_BODY},
                ],
            },
        ],
    },
}
