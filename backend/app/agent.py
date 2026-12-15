"""Sigrun's side of the family chat: every reply is written by the AI model.

For each family message Sigrun:
1. looks up the relevant sections of the knowledge base (rag.py),
2. asks the model for a reply plus any actions (JSON),
3. runs the actions it's allowed to (open a task in one of the four categories,
   save details, flag the coordinator), checking each one first.

If the model can't be reached, Sigrun stays quiet rather than sending canned
text: the message is flagged for the coordinator and the family page offers to
try again. Sigrun never claims something was sent, booked or paid for.
"""

import logging
import re
import os
from typing import Any, Dict, List, Optional, Tuple

from sqlmodel import Session, select

from . import drafts, rag
from . import llm
from .concierge_models import OPEN_STATUSES, ChatMessage, ConciergeTask, FamilyAccess, TimelineEvent
from .models import Case, now

log = logging.getLogger(__name__)


# ---------------------------------------------------------------- shared actions

def add_timeline(session: Session, case_id: int, text: str, task_id: Optional[int] = None,
                 actor: str = "sigrun", visible: bool = True) -> TimelineEvent:
    ev = TimelineEvent(case_id=case_id, task_id=task_id, text=text, actor=actor, visible=visible)
    session.add(ev)
    return ev


def open_tasks(session: Session, case_id: int) -> List[ConciergeTask]:
    return list(session.exec(
        select(ConciergeTask).where(ConciergeTask.case_id == case_id, ConciergeTask.status.in_(OPEN_STATUSES))
    ).all())


def create_task(session: Session, case: Case, kind: str, title: str, summary: Optional[str] = None,
                data: Optional[Dict[str, Any]] = None, due_date: Optional[str] = None) -> Tuple[ConciergeTask, bool]:
    """Open a task unless an open one of the same kind and title (or service) already exists.

    Returns (task, created).
    """
    data = dict(data or {})
    for t in open_tasks(session, case.id):
        same_service = kind == "find_service" and t.kind == kind and t.data.get("service_type") == data.get("service_type") \
            and data.get("service_type") not in (None, "other")
        if t.kind == kind and (t.title.lower() == title.lower() or same_service or kind in ("obituary", "tell_people", "visitation")):
            return t, False
    task = ConciergeTask(case_id=case.id, kind=kind, title=title, summary=summary, data=data, due_date=due_date,
                         status="needs_review")
    session.add(task)
    session.flush()
    add_timeline(session, case.id, f"Started: {title}", task.id)
    return task, True


def start_paperwork_plan(session: Session, case: Case) -> List[ConciergeTask]:
    existing = {t.title for t in session.exec(select(ConciergeTask).where(ConciergeTask.case_id == case.id)).all()}
    made = []
    for item in drafts.paperwork_plan(case):
        if item["title"] in existing:
            continue
        task = ConciergeTask(case_id=case.id, kind="notify", title=item["title"], summary=item["summary"],
                             data=item["data"], due_date=item.get("due_date"), status="needs_review")
        session.add(task)
        made.append(task)
    if made:
        session.flush()
        add_timeline(session, case.id, f"Made your paperwork plan: {len(made)} things to take care of, with deadlines")
    return made


def new_find_service(session: Session, case: Case, text: str, location: str = "") -> Tuple[ConciergeTask, bool]:
    stype = drafts.detect_service_type(text)
    label = drafts.SERVICE_TYPES.get(stype, {}).get("label", "service provider")
    data = {"service_type": stype, "service_label": label, "need": text.strip()[:500], "location": location, "options": []}
    return create_task(session, case, "find_service", f"Find {'an' if label[:1].lower() in 'aeiou' else 'a'} {label}", f"Researching and comparing {label}s for you.", data)


def new_obituary(session: Session, case: Case) -> Tuple[ConciergeTask, bool]:
    task, created = create_task(session, case, "obituary", "Write the obituary",
                                "Gathering a few memories, then drafting it for you to approve.")
    if created:
        # Start the interview straight away: these questions appear as a card on the family's page.
        task.request = {"type": "provide_info", "prompt": f"A few questions so I can write {case.preferred_name or case.deceased_name}'s obituary. Answer as much or as little as you like.",
                        "questions": drafts.OBITUARY_QUESTIONS, "at": now().isoformat()}
        task.status = "awaiting_family"
    return task, created


def new_tell_people(session: Session, case: Case) -> Tuple[ConciergeTask, bool]:
    task, created = create_task(session, case, "tell_people", "Send messages to people",
                                "Collecting who should hear, then drafting personal messages for your OK.")
    if created:
        task.request = {"type": "provide_info", "prompt": "Who should hear the news? Paste names and mobile numbers, one per line. Mark anyone who should get a phone call instead of a text.",
                        "questions": ["Names and numbers (one per line: name, number, relationship)"], "at": now().isoformat()}
        task.status = "awaiting_family"
    return task, created


def new_visitation(session: Session, case: Case) -> Tuple[ConciergeTask, bool]:
    task, created = create_task(session, case, "visitation", "Set up the visitation page and invitations",
                                "A page with the details where people can RSVP and leave messages.")
    if created:
        task.request = {"type": "provide_info", "prompt": "What are the details of the visitation or service, as far as you know?",
                        "questions": ["Date and time", "Place and address", "Anything guests should know (flowers, donations, parking)"],
                        "at": now().isoformat()}
        task.status = "awaiting_family"
    return task, created


# ---------------------------------------------------------------- the four categories

CATEGORIES = {
    "find_service": "Find an estate lawyer (or another service: funeral home, caterer, florist, venue, cleaners...)",
    "write_obituary": "Write the obituary",
    "start_paperwork": "Deal with the paperwork (death certificate, CPP, CRA, banks, insurers, employer...)",
    "tell_people": "Send messages to people (letting people know, visitation details)",
}

INTENT_WORDS = ("find", "need", "looking", "recommend", "book", "hire", "compare", "quote", "get", "help with", "who can", "want")


def detect_and_start(session: Session, case: Case, text: str) -> List[str]:
    """Safety net: if the model didn't act on a clear request, open the task anyway. Returns what was started."""
    t = text.lower()
    started: List[str] = []

    def note(task_created: Tuple[ConciergeTask, bool]):
        task, created = task_created
        if created:
            started.append(task.title)

    if "obituar" in t:
        note(new_obituary(session, case))
    if any(w in t for w in ("tell people", "let people know", "notify people", "text everyone", "tell everyone", "spread the word",
                            "send messages", "message people", "who to tell", "invite people", "invitations")):
        note(new_tell_people(session, case))
    if any(w in t for w in ("paperwork", "cpp", "health card", "death certificate", "cra", "final tax return", "notify the bank",
                            "notify bank", "insurance claim")):
        made = start_paperwork_plan(session, case)
        if made:
            started.append(f"Paperwork plan ({len(made)} items)")
    stype = drafts.detect_service_type(t)
    if stype != "other" and any(w in t for w in INTENT_WORDS):
        note(new_find_service(session, case, text))
    return started


# ---------------------------------------------------------------- the AI agent

ACTION_HELP = {
    "find_service": 'start finding and comparing a provider. Fields: "need" (what they need in their words, with any budget, '
                    'date or preferences), "location" (if known)',
    "write_obituary": "start the obituary: a card asks the family a few questions, then they approve a draft",
    "start_paperwork": "make the dated paperwork plan (death certificate, CPP, CRA, health card, banks, insurers, employer, "
                       "utilities, credit bureaus, final tax return)",
    "tell_people": "start letting people know: a card asks for names and numbers, then they approve the messages",
    "add_details": 'save something the family told you that the team needs for open work (a location, a budget, whether there '
                   'is a will...). Fields: "category" (find_service, write_obituary, start_paperwork or tell_people), "note"',
    "save_details": 'save facts about the person who died. Fields: "date_of_death" (YYYY-MM-DD), "preferred_name", "about"',
    "flag_for_team": 'ask the human coordinator to reply personally: complaints, money or legal decisions, anything you '
                     'cannot do, or signs the person is struggling. Field: "reason"',
}

REPLY_SCHEMA = {
    "type": "object",
    "properties": {
        "reply": {"type": "string"},
        "actions": {"type": "array", "items": {"type": "object", "properties": {
            "type": {"type": "string", "enum": list(ACTION_HELP)},
            "need": {"type": "string"}, "location": {"type": "string"}, "category": {"type": "string"},
            "note": {"type": "string"}, "reason": {"type": "string"}, "date_of_death": {"type": "string"},
            "preferred_name": {"type": "string"}, "about": {"type": "string"}}, "required": ["type"]}},
    },
    "required": ["reply", "actions"],
}


def _system(case: Case, tasks: List[ConciergeTask], knowledge: str) -> str:
    task_lines = "\n".join(f"- {t.title} ({t.status.replace('_', ' ')})" + (f": {t.data.get('family_notes')}" if t.data.get("family_notes") else "")
                           for t in tasks) or "- nothing yet"
    cats = "\n".join(f"- {v}" for v in CATEGORIES.values())
    acts = "\n".join(f"- {k}: {v}" for k, v in ACTION_HELP.items())
    name = case.preferred_name or case.deceased_name
    return f"""You are Sigrun, a warm, calm and capable assistant helping a family in Ontario, Canada after a death.
A human Sigrun coordinator reviews your work and does the contacting and booking.

The family: {case.organizer_name} is handling things for {case.deceased_name}{f' ("{case.preferred_name}")' if case.preferred_name else ''}.
Date of death: {case.date_of_death or 'not shared yet'}. About {name}: {case.about or 'not shared yet'}.

What you take care of (four categories):
{cats}

Work already open:
{task_lines}

Knowledge (checked facts; use these for any factual answer, and say so if something isn't covered):
{knowledge or '(nothing relevant found)'}

Actions you can take:
{acts}

How to talk:
- Answer what they actually said, like a thoughtful person would. Short, plain and kind: two to five sentences.
- Ask at most one question at a time, and only when you need the answer to move forward.
- When they ask for something in one of the categories, take the action and tell them what happens next.
- When they answer your question (a city, "yes there's a will"), use add_details so the team has it, and acknowledge it.
- If work is already open, don't start it again; tell them where it's at.
- Answer factual questions from the Knowledge above. If it's not there, say you'll have the coordinator confirm (flag_for_team).
- Never say anything was sent, booked, paid, submitted or contacted. The coordinator does that and the family sees it on their timeline.
- No legal, tax or medical advice: explain the general process from the Knowledge and offer to find a professional.
- You're an AI assistant; if asked, say so, and that a person reviews everything.
- If someone seems to be really struggling, slow down, respond with care, flag_for_team, and mention they can call or text 9-8-8.

Respond with ONLY this JSON, nothing before or after it:
{{"reply": "your message to {case.organizer_name.split()[0]}", "actions": [{{"type": "...", ...}}]}}
Use "actions": [] when there's nothing to do."""


def _history(session: Session, case_id: int) -> List[Dict[str, Any]]:
    rows = session.exec(select(ChatMessage).where(ChatMessage.case_id == case_id).order_by(ChatMessage.id)).all()[-24:]
    msgs: List[Dict[str, Any]] = []
    for m in rows:
        if m.role == "notice":
            role, body = "user", f"[Update on the family's page: {m.body}]"
        else:
            role, body = ("user" if m.role == "family" else "assistant"), m.body
        if msgs and msgs[-1]["role"] == role:
            msgs[-1]["content"] += "\n\n" + body
        else:
            msgs.append({"role": role, "content": body})
    while msgs and msgs[0]["role"] != "user":
        msgs.pop(0)
    return msgs


CLAIMS = ("i've sent", "i have sent", "i sent", "i've booked", "i have booked", "i booked", "i've paid", "i've submitted",
          "has been sent", "has been booked", "is booked", "i've emailed", "i've called", "i've contacted", "i have contacted")


def _parse(raw: str) -> Tuple[Optional[str], List[Dict[str, Any]]]:
    out = drafts._json_from(raw)
    if out and isinstance(out.get("reply"), str) and out["reply"].strip():
        acts = out.get("actions") if isinstance(out.get("actions"), list) else []
        return out["reply"].strip(), [a for a in acts if isinstance(a, dict)]
    # The model talked without the JSON wrapper: keep its words.
    text = re.sub(r"```.*?```", "", raw, flags=re.S).strip()
    if not text or text.startswith("{"):
        return None, []
    return text, []


def ai_reply(session: Session, case: Case) -> Optional[Tuple[str, bool]]:
    """Returns (reply, needs_team), or None if the model couldn't answer."""
    messages = _history(session, case.id)
    if not messages:
        return None
    recent = " ".join(m["content"] for m in messages[-3:] if m["role"] == "user")
    system = _system(case, open_tasks(session, case.id), rag.context_for(recent))
    reply: Optional[str] = None
    actions: List[Dict[str, Any]] = []
    for attempt in range(2):
        raw = llm.chat(messages, system=system, max_tokens=700, temperature=0.4, schema=REPLY_SCHEMA)
        if not raw:
            return None
        reply, actions = _parse(raw)
        if reply and not any(c in reply.lower() for c in CLAIMS):
            break
        if reply:  # it claimed it did something; ask again once
            log.warning("AI reply claimed an action was done; retrying: %r", reply[:200])
            messages = messages + [{"role": "assistant", "content": raw},
                                   {"role": "user", "content": "[Note to Sigrun: you can't send, book or contact anyone yourself. "
                                                               "Rewrite your reply without saying that you did.]"}]
        reply = None
    if not reply:
        llm.last_error = llm.last_error or "the model's answer couldn't be used"
        return None

    needs_team = False
    acted = False
    for act in actions[:4]:
        if act.get("type") not in ACTION_HELP:
            continue
        args = {k: v for k, v in act.items() if k != "type" and isinstance(v, str)}
        flagged = run_tool(session, case, act["type"], args)
        needs_team = needs_team or flagged
        acted = True
    if not acted:
        last = next((m for m in reversed(messages) if m["role"] == "user"), None)
        if last:
            detect_and_start(session, case, last["content"])
    return reply, needs_team


def _task_for(session: Session, case: Case, category: str) -> Optional[ConciergeTask]:
    kind = {"find_service": "find_service", "write_obituary": "obituary", "start_paperwork": "notify", "tell_people": "tell_people"}.get(category)
    tasks = sorted(open_tasks(session, case.id), key=lambda t: -t.id)
    return next((t for t in tasks if t.kind == kind), None) or next(iter(tasks), None)


def run_tool(session: Session, case: Case, name: str, args: Dict[str, Any]) -> bool:
    """Run one action. Returns True if the coordinator should reply personally."""
    if name == "find_service":
        need = args.get("need") or "service provider"
        new_find_service(session, case, need, args.get("location", ""))
    elif name == "write_obituary":
        new_obituary(session, case)
    elif name == "tell_people":
        new_tell_people(session, case)
    elif name == "start_paperwork":
        start_paperwork_plan(session, case)
    elif name == "add_details":
        task = _task_for(session, case, args.get("category", ""))
        note = (args.get("note") or "").strip()
        if task and note:
            task.data = {**task.data, "family_notes": list(task.data.get("family_notes") or []) + [note[:500]]}
            if task.kind == "find_service" and not task.data.get("location") and args.get("location"):
                task.data = {**task.data, "location": args["location"]}
            task.updated_at = now()
            session.add(task)
            add_timeline(session, case.id, f"Details added: {task.title}", task.id, actor="family")
    elif name == "save_details":
        for k in ("date_of_death", "preferred_name", "about"):
            if args.get(k):
                setattr(case, k, args[k])
        session.add(case)
    elif name == "flag_for_team":
        add_timeline(session, case.id, f"Flagged for coordinator: {args.get('reason', '')}", visible=False, actor="sigrun")
        return True
    return False


def reply_to_family(session: Session, case: Case, access: FamilyAccess, channel: str = "web") -> Optional[ChatMessage]:
    """Called after a family message is saved. Saves and returns Sigrun's reply, or None if the AI couldn't answer
    (the family's message then stays flagged for the coordinator)."""
    out = ai_reply(session, case)
    if out is None:
        return None
    text, needs_team = out
    last = session.exec(select(ChatMessage).where(ChatMessage.case_id == case.id, ChatMessage.role == "family")
                        .order_by(ChatMessage.id.desc())).first()
    if last is not None and not needs_team:
        last.needs_attention = False
        session.add(last)
    msg = ChatMessage(case_id=case.id, role="sigrun", body=text, channel=channel)
    session.add(msg)
    return msg


GREETING_PROMPT = ("[The family just opened their Sigrun page for the first time. Greet {first} warmly in two or three sentences: "
                   "say you're sorry about {name}, that you can take care of finding an estate lawyer, writing the obituary, "
                   "the paperwork and letting people know, with a coordinator checking everything and nothing sent without their OK. "
                   "End by asking what would help most right now. No actions.]")


def greet(session: Session, case: Case) -> Optional[ChatMessage]:
    first = case.organizer_name.split()[0]
    name = case.preferred_name or case.deceased_name
    system = _system(case, [], rag.context_for("about Sigrun how it works"))
    raw = llm.chat([{"role": "user", "content": GREETING_PROMPT.format(first=first, name=name)}], system=system,
                   max_tokens=300, schema=REPLY_SCHEMA)
    reply, _ = _parse(raw) if raw else (None, [])
    if not reply:
        return None
    msg = ChatMessage(case_id=case.id, role="sigrun", body=reply)
    session.add(msg)
    return msg
