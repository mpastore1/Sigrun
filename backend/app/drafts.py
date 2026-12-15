"""AI drafts for concierge tasks.

Every function returns something useful without an API key (a careful
template), and a more personal draft when an AI model is set up (AI_PROVIDER).
Nothing here sends anything: the team reviews every draft first.
"""

import json
import logging
import os
import re
from datetime import date, timedelta
from typing import Any, Dict, List, Optional
from urllib.parse import quote_plus

from . import llm
from .models import Case

log = logging.getLogger(__name__)

LSO_REFERRAL = "https://lso.ca/public-resources/finding-a-lawyer-or-paralegal/law-society-referral-service"


def ask_ai(system: str, prompt: str, max_tokens: int = 1200) -> Optional[str]:
    """Return the model's text, or None if no AI is set up or the call fails."""
    return llm.complete(system, prompt, max_tokens=max_tokens)


def _json_from(text: Optional[str]) -> Optional[Dict[str, Any]]:
    if not text:
        return None
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except ValueError:
        return None


def family_name(case: Case) -> str:
    parts = case.deceased_name.strip().split()
    return parts[-1] if len(parts) > 1 else case.deceased_name


def nice_date(iso: Optional[str]) -> str:
    try:
        d = date.fromisoformat(iso or "")
        return f"{d.strftime('%B')} {d.day}, {d.year}"
    except ValueError:
        return iso or ""


# ---------------------------------------------------------------- services

SERVICE_TYPES: Dict[str, Dict[str, Any]] = {
    "lawyer": {
        "label": "estate lawyer",
        "words": ("lawyer", "legal", "probate", "the will", "a will", "estate lawyer", "notary", "paralegal"),
        "criteria": ["Practises estate law (wills and probate) in Ontario", "Offers a free or low-cost first consultation",
                     "Clear fees: hourly rate or flat fee for probate", "Near the family, or meets by video"],
        "questions": ["Do you offer a free first consultation?", "Is probate likely to be needed for this estate?",
                      "How do you charge: hourly or a flat fee?", "What should the executor bring to the first meeting?"],
        "links": [{"label": "Law Society Referral Service (free 30-minute consult)", "url": LSO_REFERRAL}],
    },
    "funeral_home": {
        "label": "funeral home",
        "words": ("funeral home", "funeral director", "cremation", "burial", "crematorium", "cemetery"),
        "criteria": ["Licensed in Ontario", "Shares its price list up front", "Offers the service the family wants (cremation, burial, visitation)",
                     "Respects the family's faith or traditions", "Close to where family and friends live"],
        "questions": ["Could you send your full price list?", "What would a [cremation / burial] with a visitation cost, all in?",
                      "What dates and times are available for a visitation?", "Which items are optional?"],
        "links": [],
    },
    "caterer": {
        "label": "caterer",
        "words": ("cater", "food", "reception", "lunch", "refreshments"),
        "criteria": ["Has done funeral or memorial receptions", "Can deliver to the venue on the date", "Price per person within budget",
                     "Handles dietary needs"],
        "questions": ["Are you available on [date] for about [number] people?", "What is your price per person for a light reception?",
                      "Do you deliver, set up and clear away?", "Can you handle dietary restrictions?"],
        "links": [],
    },
    "florist": {
        "label": "florist",
        "words": ("flower", "florist", "wreath", "arrangement"),
        "criteria": ["Delivers to the funeral home on time", "Sympathy arrangements within budget"],
        "questions": ["Can you deliver to [funeral home] on [date] by [time]?", "What sympathy arrangements do you offer in the [budget] range?"],
        "links": [],
    },
    "venue": {
        "label": "reception venue",
        "words": ("venue", "hall", "room", "space", "celebration of life"),
        "criteria": ["Available on the date", "Fits the expected number of guests", "Allows outside catering, or has its own",
                     "Accessible and has parking"],
        "questions": ["Is the space free on [date] from [time] to [time]?", "How many guests does it hold?",
                      "Can we bring our own caterer?", "What does it cost, including any fees?"],
        "links": [],
    },
    "officiant": {
        "label": "officiant or celebrant",
        "words": ("officiant", "celebrant", "clergy", "priest", "minister", "rabbi", "imam", "pastor"),
        "criteria": ["Fits the family's faith or a non-religious service", "Available on the date", "Willing to meet the family first"],
        "questions": ["Are you available on [date]?", "Would you meet the family beforehand to learn about [name]?", "What is your fee?"],
        "links": [],
    },
    "home": {
        "label": "home service",
        "words": ("clean", "clear out", "estate sale", "junk", "movers", "moving", "repair", "landscap", "painter", "handyman", "locksmith", "realtor"),
        "criteria": ["Insured, with good recent reviews", "Can come within the family's timeline", "Clear written quote"],
        "questions": ["When could you come to see the job?", "Can you give a written quote?", "Are you insured?"],
        "links": [],
    },
}


def detect_service_type(text: str) -> str:
    t = (text or "").lower()
    for key, spec in SERVICE_TYPES.items():
        if any(w in t for w in spec["words"]):
            return key
    return "other"


def _search_links(service_label: str, location: str) -> List[Dict[str, str]]:
    q = f"{service_label} near {location}" if location else service_label
    return [
        {"label": f"Google Maps: {q}", "url": "https://www.google.com/maps/search/" + quote_plus(q)},
        {"label": f"Google: {q}", "url": "https://www.google.com/search?q=" + quote_plus(q + " reviews")},
    ]


def outreach_template(case: Case, service_label: str, need: str) -> Dict[str, str]:
    org = case.organizer_name
    subject = f"Inquiry from the {family_name(case)} family: {service_label}"
    body = (
        "Hello {provider},\n\n"
        f"I'm writing from Sigrun, a service helping the {family_name(case)} family after the recent death of "
        f"{case.deceased_name}. They're looking for a {service_label}"
        + (f": {need}" if need else "")
        + ".\n\nCould you let us know:\n"
        "- your availability\n- your prices, or a quote\n- anything you'd need from the family\n\n"
        f"I'm coordinating on behalf of {org}, who will make the final decision. "
        "Thank you, and please reply to this email.\n\nWarm regards,\nSigrun, on behalf of the "
        f"{family_name(case)} family"
    )
    return {"subject": subject, "body": body}


def plan_service_search(case: Case, data: Dict[str, Any]) -> Dict[str, Any]:
    service_type = data.get("service_type") or detect_service_type(data.get("need", ""))
    spec = SERVICE_TYPES.get(service_type, {"label": data.get("service_label") or "service provider", "criteria": [], "questions": [], "links": []})
    label = data.get("service_label") or spec["label"]
    location = data.get("location") or ""
    need = data.get("need") or ""
    plan = {
        "service_type": service_type,
        "service_label": label,
        "criteria": list(spec["criteria"]),
        "questions": list(spec["questions"]),
        "search_links": spec["links"] + _search_links(label, location),
        "outreach": outreach_template(case, label, need),
        "source": "template",
    }
    out = _json_from(ask_ai(
        "You help a funeral concierge team plan how to find and compare a service provider for a grieving family "
        "in Ontario, Canada. Be practical and brief. Never invent provider names, prices or facts. Output only JSON.",
        f"""Service needed: {label}
What the family said: {need or 'nothing more'}
Location: {location or 'unknown'}
Person who died: {case.deceased_name}; family contact: {case.organizer_name}
About them: {case.about or 'not given'}

Return JSON with keys:
"criteria": 3-5 short things to compare providers on,
"questions": 3-5 questions to ask each provider,
"outreach_subject": an email subject,
"outreach_body": a short, warm email to a provider. Address it "Hello {{provider}}," (keep that literal placeholder).
It is written by Sigrun, a service helping the family, says the family contact makes the final decision, and asks for availability and prices.""",
    ))
    if out and out.get("outreach_body") and "{provider}" in out["outreach_body"]:
        plan.update(
            criteria=out.get("criteria") or plan["criteria"],
            questions=out.get("questions") or plan["questions"],
            outreach={"subject": out.get("outreach_subject") or plan["outreach"]["subject"], "body": out["outreach_body"]},
            source="ai",
        )
    return plan


# ---------------------------------------------------------------- obituary

OBITUARY_QUESTIONS = [
    "Their full name, age, and where they lived",
    "Where they were born and grew up",
    "Who they leave behind (partner, children, grandchildren, siblings) and anyone who died before them",
    "Their work, passions, and what people loved about them",
    "A story or detail that captures who they were",
    "Service details, and where to send donations or flowers (if anywhere)",
]


def draft_obituary(case: Case, answers: List[str]) -> Dict[str, str]:
    pairs = [(q, a.strip()) for q, a in zip(OBITUARY_QUESTIONS, answers or []) if a and a.strip()]
    facts = "\n".join(f"- {q}: {a}" for q, a in pairs)
    text = ask_ai(
        "You write warm, dignified obituaries for families in Canada. Use only the facts given; never invent names, "
        "dates, ages, places or causes of death. Plain text, 150-300 words, no headings.",
        f"Name: {case.deceased_name}\nKnown as: {case.preferred_name or 'n/a'}\nDate of death: {nice_date(case.date_of_death) or 'not given'}\n"
        f"About them, from the family: {case.about or 'n/a'}\nAnswers from the family:\n{facts or '(none yet)'}",
        900,
    )
    if text:
        return {"text": text, "source": "ai"}
    lines = [f"{case.deceased_name}" + (f", known to many as {case.preferred_name}," if case.preferred_name else "")
             + " passed away" + (f" on {nice_date(case.date_of_death)}" if case.date_of_death else "") + "."]
    for _q, a in pairs:
        lines.append(a if a.endswith(".") else a + ".")
    if case.about:
        lines.append(case.about if case.about.endswith(".") else case.about + ".")
    lines.append(f"{case.preferred_name or case.deceased_name.split()[0]} will be deeply missed.")
    return {"text": "\n\n".join(lines), "source": "template"}


# ---------------------------------------------------------------- letters

def draft_letter(case: Case, data: Dict[str, Any]) -> Dict[str, str]:
    institution = data.get("institution") or "the organization"
    details = data.get("account_details") or ""
    purpose = data.get("purpose") or "close or transfer the accounts"
    org = case.organizer_name
    text = ask_ai(
        "You write short, formal notification letters from a bereaved family (or executor) in Ontario, Canada to an "
        "institution. Use only the facts given. Leave clearly marked blanks like [account number] for anything missing. Plain text.",
        f"Institution: {institution}\nPerson who died: {case.deceased_name}\nDate of death: {nice_date(case.date_of_death) or '[date of death]'}\n"
        f"Writer: {org}\nWriter's phone: {case.organizer_phone or '[phone]'}\nAccount details known: {details or 'none'}\n"
        f"Purpose: notify of the death and {purpose}. Ask what documents they need and how to proceed. Mention a copy of the death certificate can be provided.",
        700,
    )
    if text:
        return {"text": text, "source": "ai"}
    body = (
        f"To: {institution}\n\nRe: {case.deceased_name}" + (f", {details}" if details else ", [account number]") + "\n\n"
        "To whom it may concern,\n\n"
        f"I am writing to let you know that {case.deceased_name} died on {nice_date(case.date_of_death) or '[date of death]'}. "
        f"I am [their executor / family member], and I would like to {purpose}.\n\n"
        "Please let me know what documents you need and the next steps. I can provide a copy of the death certificate.\n\n"
        f"Thank you,\n{org}\n{case.organizer_phone or '[phone]'}"
    )
    return {"text": body, "source": "template"}


# ---------------------------------------------------------------- Ontario paperwork plan

def _add_months(d: date, months: int) -> date:
    y, m = divmod(d.month - 1 + months, 12)
    year, month = d.year + y, m + 1
    for day in (d.day, 30, 29, 28):
        try:
            return date(year, month, day)
        except ValueError:
            continue
    return d


def paperwork_plan(case: Case) -> List[Dict[str, Any]]:
    """The official notifications most Ontario families deal with, with deadlines where they're fixed."""
    try:
        dod = date.fromisoformat(case.date_of_death or "")
    except ValueError:
        dod = None
    cpp_due = (dod + timedelta(days=60)).isoformat() if dod else None
    if dod:
        tax_due = date(dod.year + 1, 4, 30) if dod.month <= 10 else _add_months(dod, 6)
    else:
        tax_due = None
    return [
        {"title": "Order the death certificate", "summary": "From ServiceOntario, once the funeral home has registered the death.",
         "data": {"how": "Order online, by mail or in person. Order several copies.",
                  "link": "https://www.ontario.ca/page/get-or-replace-an-ontario-death-certificate", "letter": False}},
        {"title": "Apply for the CPP death benefit", "summary": "Up to $5,000 for eligible contributors. The executor should apply within 60 days.",
         "due_date": cpp_due,
         "data": {"how": "The executor applies; Sigrun can fill in the form for them to sign.",
                  "link": "https://www.canada.ca/en/services/benefits/publicpensions/cpp/cpp-death-benefit.html", "letter": False}},
        {"title": "Tell the CRA and federal programs", "summary": "Stops benefit payments and starts the tax side.",
         "data": {"how": "Use the federal checklist of who to contact.",
                  "link": "https://www.canada.ca/en/services/benefits/notify-government-death/checklist.html", "letter": False}},
        {"title": "Cancel the Ontario health card", "summary": "At any ServiceOntario centre, with the health card.",
         "data": {"how": "Visit a ServiceOntario centre.", "link": "https://www.ontario.ca/page/replace-cancel-or-change-information-your-health-card",
                  "letter": False}},
        {"title": "Notify the bank(s)", "summary": "Their estates department will explain how to close or transfer accounts.",
         "data": {"institution": "", "purpose": "close or transfer the accounts", "letter": True}},
        {"title": "Notify insurance companies", "summary": "Life insurance claims, and home or car policies.",
         "data": {"institution": "", "purpose": "start any life insurance claim and update other policies", "letter": True}},
        {"title": "Notify the pension plan or employer", "summary": "Final pay, workplace benefits and any survivor pension.",
         "data": {"institution": "", "purpose": "arrange final pay, benefits and any survivor pension", "letter": True}},
        {"title": "Cancel phone, utilities and subscriptions", "summary": "Stops bills and recurring charges.",
         "data": {"institution": "", "purpose": "cancel or transfer the account", "letter": True}},
        {"title": "Flag the credit file with Equifax and TransUnion", "summary": "Helps prevent identity theft.",
         "data": {"institution": "Equifax Canada and TransUnion Canada", "purpose": "flag the credit file as deceased", "letter": True}},
        {"title": "File the final tax return", "summary": "Usually done by the executor or an accountant.",
         "due_date": tax_due.isoformat() if tax_due else None,
         "data": {"how": "Due April 30 of the next year for deaths January–October; six months after the death for November–December.",
                  "letter": False}},
    ]
