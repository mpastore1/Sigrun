"""Concierge API.

/api/family/{token}/...  the family's private page (no login: the link is the key)
/api/ops/...             the concierge team's dashboard (needs the operator token)
/api/auth/login          operator sign-in
/api/sms/inbound         Twilio webhook: families texting Sigrun
"""

import logging
import os
from typing import Any, Dict, List, Optional
from urllib.parse import parse_qs
from xml.sax.saxutils import escape

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel
from sqlmodel import Session, select

from . import agent, auth, drafts, sms
from .concierge_models import (
    FAMILY_LABEL, KINDS, OPEN_STATUSES, REQUEST_TYPES, STATUSES,
    ChatMessage, ConciergeTask, FamilyAccess, TimelineEvent,
)
from .db import get_session
from .models import Case, ContactImport, now

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api")


def public_base() -> str:
    return os.getenv("PUBLIC_BASE_URL", "http://localhost:5173").rstrip("/")


def family_link(access: FamilyAccess) -> str:
    return f"{public_base()}/f/{access.token}"


# ================================================================ helpers

def _access(session: Session, token: str) -> FamilyAccess:
    a = session.exec(select(FamilyAccess).where(FamilyAccess.token == token)).first()
    if not a:
        raise HTTPException(404, "This link isn't valid. Please check it or contact your Sigrun coordinator.")
    return a


def _case(session: Session, case_id: int) -> Case:
    c = session.get(Case, case_id)
    if not c:
        raise HTTPException(404, "Case not found")
    return c


def _task(session: Session, task_id: int) -> ConciergeTask:
    t = session.get(ConciergeTask, task_id)
    if not t:
        raise HTTPException(404, "Task not found")
    return t


def _access_for_case(session: Session, case_id: int) -> FamilyAccess:
    a = session.exec(select(FamilyAccess).where(FamilyAccess.case_id == case_id)).first()
    if not a:  # cases made with the earlier prototype get a link on first use
        a = FamilyAccess(case_id=case_id, phone=sms.normalize_phone(_case(session, case_id).organizer_phone))
        session.add(a)
        session.flush()
    return a


def text_family(access: FamilyAccess, body: str) -> None:
    """Also send by text when the family prefers it (and Twilio is set up)."""
    if access.channel in ("sms", "both") and access.phone:
        res = sms.send_sms(access.phone, body)
        if not res.ok:
            log.warning("Could not text family for case %s: %s", access.case_id, res.error)


def _touch(task: ConciergeTask, **changes: Any) -> None:
    for k, v in changes.items():
        setattr(task, k, v)
    task.updated_at = now()


def family_task_view(t: ConciergeTask) -> Dict[str, Any]:
    return {
        "id": t.id, "kind": t.kind, "title": t.title, "summary": t.summary, "status": t.status,
        "status_label": FAMILY_LABEL.get(t.status, t.status), "due_date": t.due_date,
        "request": t.request if t.status == "awaiting_family" else None,
        "result": t.data.get("result"), "updated_at": t.updated_at,
    }


ORDER = {"awaiting_family": 0, "in_progress": 1, "waiting": 2, "needs_review": 3, "new": 3, "done": 5, "cancelled": 6}


# ================================================================ family

class StartBody(BaseModel):
    deceased_name: str
    preferred_name: Optional[str] = None
    date_of_death: Optional[str] = None
    about: Optional[str] = None
    organizer_name: str
    organizer_phone: Optional[str] = None
    channel: str = "web"


@router.post("/family/start", status_code=201)
def family_start(body: StartBody, session: Session = Depends(get_session)):
    if not body.deceased_name.strip() or not body.organizer_name.strip():
        raise HTTPException(422, "Please share both names.")
    case = Case(deceased_name=body.deceased_name.strip(), preferred_name=body.preferred_name, date_of_death=body.date_of_death,
                about=body.about, organizer_name=body.organizer_name.strip(), organizer_phone=body.organizer_phone)
    session.add(case)
    session.flush()
    channel = body.channel if body.channel in ("web", "sms", "both") else "web"
    access = FamilyAccess(case_id=case.id, channel=channel, phone=sms.normalize_phone(body.organizer_phone))
    session.add(access)
    first = case.organizer_name.split()[0]
    agent.add_timeline(session, case.id, "You started with Sigrun")
    session.commit()
    if access.phone and channel in ("sms", "both"):
        text_family(access, f"Hi {first}, this is Sigrun. You can text me here any time. Your page: {family_link(access)}")
    return {"token": access.token}


@router.get("/family/{token}")
def family_page(token: str, session: Session = Depends(get_session), ai_error: bool = False):
    access = _access(session, token)
    case = _case(session, access.case_id)
    tasks = session.exec(select(ConciergeTask).where(ConciergeTask.case_id == case.id, ConciergeTask.status != "cancelled")).all()
    tasks = sorted(tasks, key=lambda t: (ORDER.get(t.status, 4), t.due_date or "9999", t.id))
    chat = session.exec(select(ChatMessage).where(ChatMessage.case_id == case.id).order_by(ChatMessage.id)).all()
    talk = [m for m in chat if m.role != "notice"]
    timeline = session.exec(select(TimelineEvent).where(TimelineEvent.case_id == case.id, TimelineEvent.visible == True)  # noqa: E712
                            .order_by(TimelineEvent.id.desc())).all()
    return {
        "case": {"deceased_name": case.deceased_name, "preferred_name": case.preferred_name, "organizer_name": case.organizer_name,
                 "date_of_death": case.date_of_death},
        "channel": access.channel,
        "tasks": [family_task_view(t) for t in tasks],
        "chat": [{"id": m.id, "role": m.role if m.role in ("family", "notice") else "sigrun", "from_team": m.role == "team",
                  "body": m.body, "created_at": m.created_at} for m in chat],
        # True when the family's last message hasn't been answered (the AI couldn't reply): the page offers "Try again".
        "awaiting_reply": bool(talk) and talk[-1].role == "family",
        "ai_error": ai_error,
        "timeline": [{"id": e.id, "text": e.text, "actor": e.actor, "created_at": e.created_at} for e in timeline[:60]],
    }


class ChatBody(BaseModel):
    body: str


@router.post("/family/{token}/chat")
def family_chat(token: str, body: ChatBody, session: Session = Depends(get_session)):
    text = body.body.strip()
    if not text:
        raise HTTPException(422, "Message is empty")
    access = _access(session, token)
    case = _case(session, access.case_id)
    session.add(ChatMessage(case_id=case.id, role="family", body=text[:4000], needs_attention=True))
    session.commit()
    reply = agent.reply_to_family(session, case, access)
    session.commit()
    return family_page(token, session, ai_error=reply is None)


@router.post("/family/{token}/retry")
def family_retry(token: str, session: Session = Depends(get_session)):
    """Ask Sigrun again to answer the family's last message."""
    access = _access(session, token)
    case = _case(session, access.case_id)
    reply = agent.reply_to_family(session, case, access)
    session.commit()
    return family_page(token, session, ai_error=reply is None)


@router.post("/family/{token}/greet")
def family_greet(token: str, session: Session = Depends(get_session)):
    """Sigrun's first message, written by the AI when the family first opens their page."""
    access = _access(session, token)
    case = _case(session, access.case_id)
    has_chat = session.exec(select(ChatMessage).where(ChatMessage.case_id == case.id, ChatMessage.role != "notice")).first()
    if has_chat:
        return family_page(token, session)
    msg = agent.greet(session, case)
    session.commit()
    return family_page(token, session, ai_error=msg is None)


class RespondBody(BaseModel):
    choice: Optional[int] = None
    text: Optional[str] = None
    answers: Optional[List[str]] = None
    approved: Optional[bool] = None
    comment: Optional[str] = None


@router.post("/family/{token}/tasks/{task_id}/respond")
def family_respond(token: str, task_id: int, body: RespondBody, session: Session = Depends(get_session)):
    access = _access(session, token)
    task = _task(session, task_id)
    if task.case_id != access.case_id:
        raise HTTPException(404, "Task not found")
    req = task.request
    if task.status != "awaiting_family" or not req:
        raise HTTPException(409, "This has already been answered.")
    kind = req.get("type")
    resp: Dict[str, Any] = {"at": now().isoformat(), "comment": (body.comment or "").strip() or None}
    if kind == "choose_option":
        opts = req.get("options") or []
        if body.choice is None or not (0 <= body.choice < len(opts)):
            raise HTTPException(422, "Please choose one of the options.")
        resp["choice"] = body.choice
        summary = f"You chose {opts[body.choice].get('label')}"
    elif kind == "approve_text":
        if body.approved is None:
            raise HTTPException(422, "Please approve or ask for changes.")
        resp["approved"] = body.approved
        resp["text"] = (body.text or req.get("text") or "").strip()
        summary = "You approved it" if body.approved else "You asked for changes"
    elif kind == "provide_info":
        answers = [a.strip() for a in (body.answers or [])]
        if not any(answers):
            raise HTTPException(422, "Please answer at least one question.")
        resp["answers"] = answers
        summary = "You shared the details"
    elif kind == "confirm":
        if body.approved is None:
            raise HTTPException(422, "Please answer yes or no.")
        resp["approved"] = body.approved
        summary = "You said yes" if body.approved else "You said no"
    else:
        raise HTTPException(422, "Unknown request")
    history = list(task.data.get("history") or []) + [{"request": req, "response": resp}]
    _touch(task, response=resp, request=None, status="needs_review", data={**task.data, "history": history})
    session.add(task)
    agent.add_timeline(session, task.case_id, f"{summary}: {task.title}", task.id, actor="family")
    note = summary + (f' (note: "{resp["comment"]}")' if resp.get("comment") else "")
    session.add(ChatMessage(case_id=task.case_id, role="notice", body=f"{task.title}: {note}", task_id=task.id, needs_attention=True))
    session.commit()
    return family_page(token, session)


# ================================================================ operator

class LoginBody(BaseModel):
    password: str


@router.post("/auth/login")
def login(body: LoginBody):
    if not auth.check_password(body.password):
        raise HTTPException(401, "That password isn't right.")
    return {"token": auth.issue_token()}


@router.get("/ops/queue")
def ops_queue(session: Session = Depends(get_session)):
    cases = {c.id: c for c in session.exec(select(Case)).all()}
    msgs = session.exec(select(ChatMessage).where(ChatMessage.needs_attention == True).order_by(ChatMessage.id)).all()  # noqa: E712
    tasks = session.exec(select(ConciergeTask).where(ConciergeTask.status.in_(OPEN_STATUSES))).all()

    def brief(t: ConciergeTask) -> Dict[str, Any]:
        c = cases.get(t.case_id)
        return {"id": t.id, "case_id": t.case_id, "case_name": c.deceased_name if c else "", "kind": t.kind, "title": t.title,
                "status": t.status, "due_date": t.due_date, "updated_at": t.updated_at}

    by_case: Dict[int, Dict[str, Any]] = {}
    for c in cases.values():
        by_case[c.id] = {"id": c.id, "deceased_name": c.deceased_name, "organizer_name": c.organizer_name, "open_tasks": 0,
                         "needs_you": 0, "created_at": c.created_at}
    for t in tasks:
        if t.case_id in by_case:
            by_case[t.case_id]["open_tasks"] += 1
            if t.status in ("new", "needs_review", "in_progress"):
                by_case[t.case_id]["needs_you"] += 1
    return {
        "messages": [{"id": m.id, "case_id": m.case_id, "case_name": cases[m.case_id].deceased_name if m.case_id in cases else "",
                      "body": m.body, "created_at": m.created_at} for m in msgs],
        "to_do": sorted([brief(t) for t in tasks if t.status in ("new", "needs_review", "in_progress")],
                        key=lambda x: (x["due_date"] or "9999", x["id"])),
        "with_family": [brief(t) for t in tasks if t.status == "awaiting_family"],
        "waiting": [brief(t) for t in tasks if t.status == "waiting"],
        "cases": sorted(by_case.values(), key=lambda x: str(x["created_at"]), reverse=True),
    }


@router.get("/ops/cases/{case_id}/concierge")
def ops_case(case_id: int, session: Session = Depends(get_session)):
    case = _case(session, case_id)
    access = _access_for_case(session, case_id)
    session.commit()
    session.refresh(case)
    session.refresh(access)
    tasks = session.exec(select(ConciergeTask).where(ConciergeTask.case_id == case_id)).all()
    tasks = sorted(tasks, key=lambda t: (t.status in ("done", "cancelled"), ORDER.get(t.status, 4), t.due_date or "9999", t.id))
    chat = session.exec(select(ChatMessage).where(ChatMessage.case_id == case_id).order_by(ChatMessage.id)).all()
    timeline = session.exec(select(TimelineEvent).where(TimelineEvent.case_id == case_id).order_by(TimelineEvent.id.desc())).all()
    return {
        "case": case.model_dump(),
        "access": {"token": access.token, "link": family_link(access), "channel": access.channel, "phone": access.phone},
        "tasks": [t.model_dump() for t in tasks],
        "chat": [m.model_dump() for m in chat],
        "timeline": [e.model_dump() for e in timeline],
        "sms_mode": sms.mode(),
    }


class AccessUpdate(BaseModel):
    channel: Optional[str] = None
    phone: Optional[str] = None


@router.patch("/ops/cases/{case_id}/access")
def ops_access(case_id: int, body: AccessUpdate, session: Session = Depends(get_session)):
    a = _access_for_case(session, case_id)
    if body.channel:
        if body.channel not in ("web", "sms", "both"):
            raise HTTPException(422, "channel must be web, sms or both")
        a.channel = body.channel
    if body.phone is not None:
        a.phone = sms.normalize_phone(body.phone) if body.phone else None
        if body.phone and not a.phone:
            raise HTTPException(422, "That phone number couldn't be read.")
    session.add(a)
    session.commit()
    return {"channel": a.channel, "phone": a.phone}


@router.post("/ops/cases/{case_id}/chat")
def ops_chat(case_id: int, body: ChatBody, session: Session = Depends(get_session)):
    text = body.body.strip()
    if not text:
        raise HTTPException(422, "Message is empty")
    access = _access_for_case(session, case_id)
    for m in session.exec(select(ChatMessage).where(ChatMessage.case_id == case_id, ChatMessage.needs_attention == True)).all():  # noqa: E712
        m.needs_attention = False
        session.add(m)
    session.add(ChatMessage(case_id=case_id, role="team", body=text))
    session.commit()
    text_family(access, text)
    return ops_case(case_id, session)


@router.post("/ops/cases/{case_id}/chat/seen")
def ops_seen(case_id: int, session: Session = Depends(get_session)):
    for m in session.exec(select(ChatMessage).where(ChatMessage.case_id == case_id, ChatMessage.needs_attention == True)).all():  # noqa: E712
        m.needs_attention = False
        session.add(m)
    session.commit()
    return {"ok": True}


class TaskCreateBody(BaseModel):
    kind: str = "other"
    title: str
    summary: Optional[str] = None
    due_date: Optional[str] = None
    data: Dict[str, Any] = {}


@router.post("/ops/cases/{case_id}/tasks", status_code=201)
def ops_create_task(case_id: int, body: TaskCreateBody, session: Session = Depends(get_session)):
    case = _case(session, case_id)
    if body.kind not in KINDS:
        raise HTTPException(422, f"kind must be one of {', '.join(KINDS)}")
    if not body.title.strip():
        raise HTTPException(422, "Give the task a title")
    data = dict(body.data)
    if body.kind == "find_service":
        need = data.get("need") or body.title
        data.setdefault("service_type", drafts.detect_service_type(need))
        data.setdefault("service_label", drafts.SERVICE_TYPES.get(data["service_type"], {}).get("label", "service provider"))
        data.setdefault("options", [])
    task = ConciergeTask(case_id=case.id, kind=body.kind, title=body.title.strip(), summary=body.summary, due_date=body.due_date,
                         data=data, status="needs_review")
    session.add(task)
    session.flush()
    agent.add_timeline(session, case.id, f"Started: {task.title}", task.id)
    session.commit()
    session.refresh(task)
    return task.model_dump()


@router.post("/ops/cases/{case_id}/paperwork-plan")
def ops_paperwork(case_id: int, session: Session = Depends(get_session)):
    made = agent.start_paperwork_plan(session, _case(session, case_id))
    session.commit()
    return {"created": len(made)}


class TaskUpdateBody(BaseModel):
    title: Optional[str] = None
    summary: Optional[str] = None
    status: Optional[str] = None
    due_date: Optional[str] = None
    data: Optional[Dict[str, Any]] = None  # merged into the task's data
    result: Optional[str] = None  # what happened, shown to the family (e.g. "Booked Thursday 2 pm with Ms. Patel")
    tell_family: Optional[str] = None  # optional chat message to the family


@router.patch("/ops/tasks/{task_id}")
def ops_update_task(task_id: int, body: TaskUpdateBody, session: Session = Depends(get_session)):
    task = _task(session, task_id)
    old_status = task.status
    changes: Dict[str, Any] = {}
    for k in ("title", "summary", "due_date"):
        v = getattr(body, k)
        if v is not None:
            changes[k] = v or None if k != "title" else v
    data = dict(task.data)
    if body.data:
        data.update(body.data)
    if body.result is not None:
        data["result"] = body.result.strip() or None
    changes["data"] = data
    if body.status:
        if body.status not in STATUSES:
            raise HTTPException(422, f"status must be one of {', '.join(STATUSES)}")
        if body.status == "awaiting_family" and not task.request:
            raise HTTPException(422, "Use 'Ask the family' to send them a question or choice.")
        changes["status"] = body.status
        if old_status == "awaiting_family" and body.status != "awaiting_family":
            changes["request"] = None
    _touch(task, **changes)
    session.add(task)
    if body.status and body.status != old_status:
        if body.status == "done":
            agent.add_timeline(session, task.case_id, f"Done: {task.title}" + (f". {data['result']}" if data.get("result") else ""), task.id)
        elif body.status == "waiting":
            agent.add_timeline(session, task.case_id, f"Waiting to hear back: {task.title}", task.id)
        elif body.status == "in_progress":
            agent.add_timeline(session, task.case_id, f"Working on it: {task.title}", task.id)
        elif body.status == "cancelled":
            agent.add_timeline(session, task.case_id, f"Stopped: {task.title}", task.id, visible=False, actor="team")
    elif body.result:
        agent.add_timeline(session, task.case_id, f"{task.title}: {body.result}", task.id)
    if body.tell_family and body.tell_family.strip():
        session.add(ChatMessage(case_id=task.case_id, role="team", body=body.tell_family.strip(), task_id=task.id))
        text_family(_access_for_case(session, task.case_id), body.tell_family.strip())
    session.commit()
    session.refresh(task)
    return task.model_dump()


class AskBody(BaseModel):
    type: str
    prompt: str
    options: Optional[List[Dict[str, Any]]] = None  # choose_option: [{label, detail}]
    text: Optional[str] = None  # approve_text
    questions: Optional[List[str]] = None  # provide_info


@router.post("/ops/tasks/{task_id}/ask")
def ops_ask(task_id: int, body: AskBody, session: Session = Depends(get_session)):
    task = _task(session, task_id)
    if body.type not in REQUEST_TYPES:
        raise HTTPException(422, f"type must be one of {', '.join(REQUEST_TYPES)}")
    if not body.prompt.strip():
        raise HTTPException(422, "Write what you're asking the family")
    req: Dict[str, Any] = {"type": body.type, "prompt": body.prompt.strip(), "at": now().isoformat()}
    if body.type == "choose_option":
        opts = [o for o in (body.options or []) if (o.get("label") or "").strip()]
        if len(opts) < 1:
            raise HTTPException(422, "Add at least one option")
        req["options"] = [{"label": o["label"].strip(), "detail": (o.get("detail") or "").strip()} for o in opts]
    elif body.type == "approve_text":
        if not (body.text or "").strip():
            raise HTTPException(422, "Add the text for them to approve")
        req["text"] = body.text.strip()
    elif body.type == "provide_info":
        qs = [q.strip() for q in (body.questions or []) if q.strip()]
        if not qs:
            raise HTTPException(422, "Add at least one question")
        req["questions"] = qs
    _touch(task, request=req, response=None, status="awaiting_family")
    session.add(task)
    agent.add_timeline(session, task.case_id, f"Needs your OK: {task.title}", task.id)
    session.add(ChatMessage(case_id=task.case_id, role="notice", body=f"Needs your OK: {task.title}", task_id=task.id))
    access = _access_for_case(session, task.case_id)
    session.commit()
    text_family(access, f"Sigrun needs your OK on: {task.title}. {family_link(access)}")
    session.refresh(task)
    return task.model_dump()


@router.post("/ops/tasks/{task_id}/draft")
def ops_draft(task_id: int, session: Session = Depends(get_session)):
    """Ask AI for this task's draft: a search plan, the obituary, or a letter. Saved into the task for you to edit."""
    task = _task(session, task_id)
    case = _case(session, task.case_id)
    data = dict(task.data)
    if task.kind == "find_service":
        data["plan"] = drafts.plan_service_search(case, data)
    elif task.kind == "obituary":
        answers = (task.response or {}).get("answers") or _last_answers(task)
        data["draft"] = drafts.draft_obituary(case, answers)
    elif task.kind == "notify":
        data["draft"] = drafts.draft_letter(case, data)
    elif task.kind == "tell_people":
        from . import ai as notice_ai
        from .models import MessageKind, Tier
        text, source = notice_ai.draft_template(MessageKind.DEATH_NOTICE, Tier.CLOSE, case, None, data.get("instructions"))
        data["draft"] = {"text": text, "source": source}
    else:
        raise HTTPException(400, "There's nothing to draft for this kind of task.")
    _touch(task, data=data)
    session.add(task)
    session.commit()
    session.refresh(task)
    return task.model_dump()


def _last_answers(task: ConciergeTask) -> List[str]:
    for h in reversed(task.data.get("history") or []):
        if h.get("response", {}).get("answers"):
            return h["response"]["answers"]
    return []


@router.post("/ops/tasks/{task_id}/import-contacts")
def ops_import_contacts(task_id: int, session: Session = Depends(get_session)):
    """Bring the names and numbers the family sent (tell_people) into the People list."""
    task = _task(session, task_id)
    answers = (task.response or {}).get("answers") or _last_answers(task)
    if not answers or not answers[0].strip():
        raise HTTPException(400, "The family hasn't sent a list yet.")
    from .main import import_contacts  # reuse the existing importer
    lines = [ln.strip().replace("\t", ",") for ln in answers[0].splitlines() if ln.strip()]
    return import_contacts(task.case_id, ContactImport(csv="\n".join(lines)), session)


# ================================================================ SMS (Twilio)

def _twiml(text: Optional[str]) -> Response:
    body = f"<Message>{escape(text)}</Message>" if text else ""
    return Response(f'<?xml version="1.0" encoding="UTF-8"?><Response>{body}</Response>', media_type="application/xml")


@router.post("/sms/inbound")
async def sms_inbound(request: Request, session: Session = Depends(get_session)):
    raw = (await request.body()).decode()
    form = {k: v[0] for k, v in parse_qs(raw).items()}
    if os.getenv("TWILIO_AUTH_TOKEN") and sms.mode() == "twilio":
        from twilio.request_validator import RequestValidator

        url = os.getenv("SMS_WEBHOOK_URL") or str(request.url)
        if not RequestValidator(os.environ["TWILIO_AUTH_TOKEN"]).validate(url, form, request.headers.get("X-Twilio-Signature", "")):
            raise HTTPException(403, "Bad signature")
    phone = sms.normalize_phone(form.get("From"))
    text = (form.get("Body") or "").strip()
    if not phone or not text:
        return _twiml(None)
    access = session.exec(select(FamilyAccess).where(FamilyAccess.phone == phone).order_by(FamilyAccess.id.desc())).first()
    if not access:
        return _twiml(f"Hi, this is Sigrun. I don't recognise this number yet. To get started, visit {public_base()}")
    case = _case(session, access.case_id)
    session.add(ChatMessage(case_id=case.id, role="family", body=text[:4000], channel="sms", needs_attention=True))
    session.commit()
    reply = agent.reply_to_family(session, case, access, channel="sms")
    session.commit()
    return _twiml(reply.body if reply else None)  # no reply: the coordinator sees it flagged and answers
