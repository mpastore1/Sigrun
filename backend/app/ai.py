"""Drafting messages with Claude.

We write ONE template per tier (with {first_name} and {link} placeholders) and
fill it in per contact. That keeps tone consistent across a tier, costs one
model call per tier instead of one per person, and means the family reviews a
handful of templates' worth of wording rather than 80 unique texts.

If ANTHROPIC_API_KEY isn't set, or the model call fails, we fall back to
plain, warm templates so the app still works.
"""

from typing import Optional
import logging
import os
import re

from .models import Case, Contact, Event, MessageKind, Tier

log = logging.getLogger(__name__)

MODEL = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-5-5")

TIER_GUIDANCE = {
    Tier.INNER: "immediate family. Very personal and gentle. (Normally they'd get a phone call first; this text follows up.)",
    Tier.CLOSE: "close friends and relatives. Personal and warm, as if from the organizer directly.",
    Tier.WIDER: "colleagues, neighbours and the wider community. Kind but a little more formal and brief.",
}

SYSTEM = """You write SMS messages for a family that has just lost someone. \
The organizer will send them from their account to people who knew the person.

Rules:
- Plain text only, no emoji, no hashtags, no markdown. Under 480 characters.
- Write in the organizer's first-person voice and sign with their first name.
- Start with "Hi {first_name}," exactly, using that literal placeholder.
- Never invent facts: no cause of death, ages, dates, places or details that aren't given.
- Don't use cliches like "passed away peacefully" unless that detail was given. "passed away" or "died" is fine.
- If a link is relevant, include the literal placeholder {link} exactly once.
- Output only the message text."""


def _name(case: Case) -> str:
    return case.preferred_name or case.deceased_name


def _first(full: str) -> str:
    return (full or "").strip().split(" ")[0] or full


def _event_summary(event: Optional[Event]) -> str:
    if not event:
        return "No event details yet."
    parts = [f"Title: {event.title}"]
    for label, value in [
        ("Starts", event.starts_at),
        ("Ends", event.ends_at),
        ("Venue", event.venue_name),
        ("Address", event.address),
        ("Livestream", "available" if event.livestream_url else None),
        ("Other details", event.details),
    ]:
        if value:
            parts.append(f"{label}: {value}")
    return "\n".join(parts)


def fallback_template(kind: MessageKind, tier: Tier, case: Case, has_event: bool) -> str:
    name = _name(case)
    org = _first(case.organizer_name)
    if kind == MessageKind.DEATH_NOTICE:
        if tier == Tier.WIDER:
            body = (
                "Hi {first_name}, I'm sorry to share that " + name + " has died. "
                "We wanted you to hear it from the family."
            )
        else:
            body = (
                "Hi {first_name}, this is " + org + ". I'm so sorry to tell you that "
                + name + " has passed away. I wanted you to hear it from us."
            )
        if has_event:
            body += " Details for the visitation are here: {link}"
        else:
            body += " We'll share details about the service soon."
        return body + f" - {org}"
    # invitation
    return (
        "Hi {first_name}, we'd be grateful to have you with us as we remember "
        + name + ". Details and RSVP: {link} - " + org
    )


def _validate(text: str) -> bool:
    return text.startswith("Hi {first_name}") and len(text) <= 600 and text.count("{link}") <= 1


def draft_template(
    kind: MessageKind,
    tier: Tier,
    case: Case,
    event: Optional[Event],
    instructions: Optional[str],
) -> tuple[str, str]:
    """Return (template, source) where source is 'claude' or 'fallback'."""
    fallback = fallback_template(kind, tier, case, event is not None)
    if not os.getenv("ANTHROPIC_API_KEY"):
        return fallback, "fallback"

    task = (
        "Write a message letting them know the person has died."
        if kind == MessageKind.DEATH_NOTICE
        else "Write an invitation to the visitation/service, asking them to RSVP."
    )
    prompt = f"""{task}

Person who died: {case.deceased_name}{f' (people called them "{case.preferred_name}")' if case.preferred_name else ''}
Date of death: {case.date_of_death or 'not given'}
Organizer (the sender): {case.organizer_name}
About the person, in the family's words: {case.about or 'not given'}

Event:
{_event_summary(event)}
Event page with details and RSVP: {'{link}' if event else 'none yet; say details will follow'}

Audience: {TIER_GUIDANCE[tier]}
Extra instructions from the family: {instructions or 'none'}"""

    try:
        import anthropic

        client = anthropic.Anthropic()
        resp = client.messages.create(
            model=MODEL,
            max_tokens=400,
            system=SYSTEM,
            messages=[{"role": "user", "content": prompt}],
        )
        text = "".join(b.text for b in resp.content if b.type == "text").strip().strip('"')
        if not _validate(text):
            log.warning("Claude draft failed validation, using fallback: %r", text)
            return fallback, "fallback"
        if not event:
            text = text.replace("{link}", "").strip()
        return text, "claude"
    except Exception:  # network, auth, rate limit...
        log.exception("Claude drafting failed, using fallback")
        return fallback, "fallback"


def fill(template: str, contact: Contact, link: str) -> str:
    out = template.replace("{first_name}", _first(contact.name)).replace("{link}", link)
    return re.sub(r"[ \t]{2,}", " ", out).strip()


# ---------------- Lawyer intake email ----------------

LAWYER_SYSTEM = """You write a short, clear first email from a grieving family member to an estate lawyer \
in Ontario, Canada, asking for an initial consultation.

Rules:
- Plain text. A one-line greeting, 2-3 short paragraphs, then the facts as a simple list, then a sign-off.
- Use ONLY the facts given. Never invent names, dates, assets or amounts. Leave out anything marked unknown.
- Warm but businesslike. No legal conclusions or advice.
- Output only the email body (no subject line)."""


def _yn(v):
    return {"yes": "Yes", "no": "No", "unsure": "Not sure"}.get((v or "").lower())


def _nice_date(iso):
    from datetime import date

    try:
        d = date.fromisoformat(iso)
        return f"{d.strftime('%B')} {d.day}, {d.year}"
    except (TypeError, ValueError):
        return iso


def estate_facts(case, estate) -> list:
    facts = [f"Name of the deceased: {case.deceased_name}"]
    if case.date_of_death:
        facts.append(f"Date of death: {_nice_date(case.date_of_death)}")
    if estate is not None:
        if _yn(estate.has_will):
            facts.append(f"Is there a will? {_yn(estate.has_will)}")
        if estate.will_location:
            facts.append(f"Where the will is: {estate.will_location}")
        if estate.executor_name:
            facts.append(f"Executor named in the will: {estate.executor_name}"
                         + (f" ({estate.executor_phone})" if estate.executor_phone else ""))
        if _yn(estate.owned_home):
            facts.append(f"Owned a home? {_yn(estate.owned_home)}")
        if estate.assets:
            facts.append(f"Other assets: {estate.assets}")
        if estate.debts:
            facts.append(f"Known debts: {estate.debts}")
    return facts


def fallback_lawyer_email(case, estate) -> str:
    org = case.organizer_name
    greeting = f"Dear {estate.lawyer_name}," if estate is not None and estate.lawyer_name else "Hello,"
    lines = [
        greeting,
        "",
        f"My name is {org}. I'm writing about the estate of {case.deceased_name}, who recently passed away. "
        "We'd like to book an initial consultation to understand what needs to happen next, including whether probate is required.",
        "",
        "Here is what we know so far:",
        *[f"- {f}" for f in estate_facts(case, estate)],
    ]
    if estate is not None and estate.questions:
        lines += ["", f"Our main questions: {estate.questions}"]
    lines += [
        "",
        "Could you let me know your availability and your fees for an initial meeting?",
        "",
        "Thank you,",
        org + (f"\n{case.organizer_phone}" if case.organizer_phone else ""),
    ]
    return "\n".join(lines)


def draft_lawyer_email(case, estate):
    """Return (subject, body, source)."""
    subject = f"Estate of {case.deceased_name}: request for a consultation"
    fallback = fallback_lawyer_email(case, estate)
    if not os.getenv("ANTHROPIC_API_KEY"):
        return subject, fallback, "fallback"
    facts = "\n".join(f"- {f}" for f in estate_facts(case, estate))
    prompt = f"""Sender: {case.organizer_name}{f' (phone {case.organizer_phone})' if case.organizer_phone else ''}
Lawyer's name: {estate.lawyer_name if estate is not None and estate.lawyer_name else 'unknown, use a neutral greeting'}

Facts:
{facts}

The family's questions: {estate.questions if estate is not None and estate.questions else 'none given; ask what the next steps are and whether probate is needed'}

Ask for their availability and fees for an initial consultation."""
    try:
        import anthropic

        resp = anthropic.Anthropic().messages.create(
            model=MODEL, max_tokens=800, system=LAWYER_SYSTEM,
            messages=[{"role": "user", "content": prompt}],
        )
        text = "".join(b.text for b in resp.content if b.type == "text").strip()
        if not text or len(text) > 4000 or case.deceased_name.split(" ")[0] not in text:
            return subject, fallback, "fallback"
        return subject, text, "claude"
    except Exception:
        log.exception("Claude lawyer email failed, using fallback")
        return subject, fallback, "fallback"
