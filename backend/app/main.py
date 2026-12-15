from typing import Optional
import csv
import io
import logging
import os
from collections import Counter
from contextlib import asynccontextmanager

from dotenv import load_dotenv

from pathlib import Path  # noqa: E402

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

from fastapi import Depends, FastAPI, HTTPException  # noqa: E402
from fastapi.middleware.cors import CORSMiddleware  # noqa: E402
from sqlmodel import Session, select  # noqa: E402

from . import ai, sms  # noqa: E402
from . import llm  # noqa: E402
from .aftercare import router as aftercare_router  # noqa: E402
from .auth import OperatorAuthMiddleware  # noqa: E402
from .concierge import router as concierge_router  # noqa: E402
from . import concierge_models  # noqa: E402,F401  (registers the tables)
from .catalog import ONTARIO_PAPERWORK  # noqa: E402
from .db import get_session, init_db  # noqa: E402
from .models import (  # noqa: E402
    RSVP,
    Case,
    CaseCreate,
    CaseUpdate,
    Contact,
    ContactCreate,
    ContactImport,
    ContactUpdate,
    DraftRequest,
    Event,
    EventUpsert,
    Message,
    MessageKind,
    OnlineAccount,
    PaperworkTask,
    MessageStatus,
    MessageUpdate,
    RSVPCreate,
    Tier,
    now,
)

logging.basicConfig(level=logging.INFO)

PUBLIC_BASE_URL = os.getenv("PUBLIC_BASE_URL", "http://localhost:5173").rstrip("/")

@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    logging.getLogger("uvicorn.error").info("Sigrun AI: %s", llm.describe())
    yield


app = FastAPI(title="Sigrun API", version="0.1.0", lifespan=lifespan)
app.include_router(aftercare_router)
app.include_router(concierge_router)
app.add_middleware(OperatorAuthMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip().rstrip("/") for o in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",") if o.strip()],
    allow_methods=["*"],
    allow_headers=["*"],
)


def _case(session: Session, case_id: int) -> Case:
    case = session.get(Case, case_id)
    if not case:
        raise HTTPException(404, "Case not found")
    return case


def _event_for(session: Session, case_id: int) -> Optional[Event]:
    return session.exec(select(Event).where(Event.case_id == case_id)).first()


def invite_link(event: Optional[Event], contact: Contact) -> str:
    if not event:
        return ""
    return f"{PUBLIC_BASE_URL}/e/{event.slug}?t={contact.invite_token}"


@app.get("/api/health")
def health():
    return {
        "ok": True,
        "sms_mode": sms.mode(),
        "ai": llm.describe(),
        "ai_error": llm.last_error,
    }


@app.get("/api/ops/ai-check")
def ai_check():
    """Team only: is the AI answering? Open it in the browser after signing in, or use the dashboard button."""
    return llm.check()


# ---------------- Cases ----------------

@app.get("/api/cases", response_model=list[Case])
def list_cases(session: Session = Depends(get_session)):
    return session.exec(select(Case).order_by(Case.created_at.desc())).all()


@app.post("/api/cases", response_model=Case, status_code=201)
def create_case(body: CaseCreate, session: Session = Depends(get_session)):
    case = Case.model_validate(body)
    session.add(case)
    session.commit()
    session.refresh(case)
    return case


@app.get("/api/cases/{case_id}", response_model=Case)
def get_case(case_id: int, session: Session = Depends(get_session)):
    return _case(session, case_id)


@app.patch("/api/cases/{case_id}", response_model=Case)
def update_case(case_id: int, body: CaseUpdate, session: Session = Depends(get_session)):
    case = _case(session, case_id)
    case.sqlmodel_update(body.model_dump(exclude_unset=True))
    session.add(case)
    session.commit()
    session.refresh(case)
    return case


@app.get("/api/cases/{case_id}/summary")
def case_summary(case_id: int, session: Session = Depends(get_session)):
    _case(session, case_id)
    contacts = session.exec(select(Contact).where(Contact.case_id == case_id)).all()
    messages = session.exec(select(Message).where(Message.case_id == case_id)).all()
    event = _event_for(session, case_id)
    rsvps = session.exec(select(RSVP).where(RSVP.event_id == event.id)).all() if event else []
    inner = [c for c in contacts if c.tier == Tier.INNER]
    accts = session.exec(select(OnlineAccount).where(OnlineAccount.case_id == case_id)).all()
    return {
        "contacts": len(contacts),
        "by_tier": {t.value: sum(1 for c in contacts if c.tier == t) for t in Tier},
        "inner_called": sum(1 for c in inner if c.called),
        "inner_total": len(inner),
        "messages": {
            kind.value: dict(Counter(m.status.value for m in messages if m.kind == kind))
            for kind in MessageKind
        },
        "has_event": event is not None,
        "event_slug": event.slug if event else None,
        "paperwork_done": sum(
            1 for t in session.exec(select(PaperworkTask).where(PaperworkTask.case_id == case_id)).all()
            if t.status in ("done", "not_needed")
        ),
        "paperwork_total": len(ONTARIO_PAPERWORK),
        "accounts": {
            "total": len(accts),
            "done": sum(1 for a in accts if a.status in ("done", "not_needed")),
        },
        "rsvp": {
            "responses": len(rsvps),
            "attending_people": sum(r.party_size for r in rsvps if r.attending == "yes"),
            "notes": sum(1 for r in rsvps if r.note),
        },
    }


# ---------------- Contacts ----------------

@app.get("/api/cases/{case_id}/contacts", response_model=list[Contact])
def list_contacts(case_id: int, session: Session = Depends(get_session)):
    _case(session, case_id)
    return session.exec(
        select(Contact).where(Contact.case_id == case_id).order_by(Contact.tier, Contact.name)
    ).all()


def _clean_contact(c: Contact) -> Contact:
    c.name = c.name.strip()
    if c.phone:
        c.phone = sms.normalize_phone(c.phone) or c.phone.strip()
    return c


@app.post("/api/cases/{case_id}/contacts", response_model=Contact, status_code=201)
def create_contact(case_id: int, body: ContactCreate, session: Session = Depends(get_session)):
    _case(session, case_id)
    if not body.name.strip():
        raise HTTPException(422, "Name is required")
    contact = _clean_contact(Contact.model_validate(body, update={"case_id": case_id}))
    session.add(contact)
    session.commit()
    session.refresh(contact)
    return contact


TIER_WORDS = {
    "1": Tier.INNER, "inner": Tier.INNER, "family": Tier.INNER, "immediate": Tier.INNER,
    "2": Tier.CLOSE, "close": Tier.CLOSE, "friend": Tier.CLOSE, "friends": Tier.CLOSE,
    "3": Tier.WIDER, "wider": Tier.WIDER, "work": Tier.WIDER, "community": Tier.WIDER,
}


@app.post("/api/cases/{case_id}/contacts/import")
def import_contacts(case_id: int, body: ContactImport, session: Session = Depends(get_session)):
    """Paste lines of: name, phone, relationship, tier (tier optional; 1/2/3 or inner/close/wider)."""
    _case(session, case_id)
    existing = {
        (c.phone or c.name.lower())
        for c in session.exec(select(Contact).where(Contact.case_id == case_id)).all()
    }
    added, skipped = [], []
    for row in csv.reader(io.StringIO(body.csv.strip())):
        row = [x.strip() for x in row]
        if not row or not row[0] or row[0].lower() == "name":
            continue
        name = row[0]
        phone = sms.normalize_phone(row[1]) if len(row) > 1 and row[1] else None
        relationship = row[2] if len(row) > 2 and row[2] else None
        tier = TIER_WORDS.get(row[3].lower(), Tier.CLOSE) if len(row) > 3 and row[3] else Tier.CLOSE
        key = phone or name.lower()
        if key in existing:
            skipped.append({"name": name, "reason": "duplicate"})
            continue
        if len(row) > 1 and row[1] and not phone:
            skipped.append({"name": name, "reason": f"couldn't read phone '{row[1]}'"})
            continue
        existing.add(key)
        c = Contact(case_id=case_id, name=name, phone=phone, relationship=relationship, tier=tier)
        session.add(c)
        added.append(name)
    session.commit()
    return {"added": len(added), "skipped": skipped}


@app.patch("/api/contacts/{contact_id}", response_model=Contact)
def update_contact(contact_id: int, body: ContactUpdate, session: Session = Depends(get_session)):
    c = session.get(Contact, contact_id)
    if not c:
        raise HTTPException(404, "Contact not found")
    c.sqlmodel_update(body.model_dump(exclude_unset=True))
    _clean_contact(c)
    session.add(c)
    session.commit()
    session.refresh(c)
    return c


@app.delete("/api/contacts/{contact_id}", status_code=204)
def delete_contact(contact_id: int, session: Session = Depends(get_session)):
    c = session.get(Contact, contact_id)
    if not c:
        raise HTTPException(404, "Contact not found")
    for m in session.exec(select(Message).where(Message.contact_id == contact_id)).all():
        if m.status == MessageStatus.SENT:
            raise HTTPException(409, "This person has already been messaged; keep them for the record.")
        session.delete(m)
    session.delete(c)
    session.commit()


# ---------------- Event ----------------

@app.get("/api/cases/{case_id}/event", response_model=Optional[Event])
def get_event(case_id: int, session: Session = Depends(get_session)):
    _case(session, case_id)
    return _event_for(session, case_id)


@app.put("/api/cases/{case_id}/event", response_model=Event)
def upsert_event(case_id: int, body: EventUpsert, session: Session = Depends(get_session)):
    _case(session, case_id)
    event = _event_for(session, case_id)
    if event:
        event.sqlmodel_update(body.model_dump())
    else:
        event = Event.model_validate(body, update={"case_id": case_id})
    session.add(event)
    session.commit()
    session.refresh(event)
    return event


# ---------------- Messages ----------------

@app.get("/api/cases/{case_id}/messages")
def list_messages(case_id: int, session: Session = Depends(get_session)):
    _case(session, case_id)
    rows = session.exec(
        select(Message, Contact)
        .join(Contact, Contact.id == Message.contact_id)
        .where(Message.case_id == case_id)
        .order_by(Contact.tier, Contact.name)
    ).all()
    return [
        {**m.model_dump(), "contact": {"id": c.id, "name": c.name, "phone": c.phone, "tier": c.tier, "relationship": c.relationship}}
        for m, c in rows
    ]


@app.post("/api/cases/{case_id}/drafts")
def create_drafts(case_id: int, body: DraftRequest, session: Session = Depends(get_session)):
    """Draft one message per contact in the chosen tiers. Nothing is sent."""
    case = _case(session, case_id)
    event = _event_for(session, case_id)
    if body.kind == MessageKind.INVITATION and not event:
        raise HTTPException(400, "Add the visitation details before drafting invitations.")

    existing = session.exec(
        select(Message).where(Message.case_id == case_id, Message.kind == body.kind)
    ).all()
    already_sent = {m.contact_id for m in existing if m.status == MessageStatus.SENT}
    skipped_by_family = {m.contact_id for m in existing if m.status == MessageStatus.SKIPPED}
    if body.replace_existing:
        for m in existing:
            if m.status in (MessageStatus.DRAFT, MessageStatus.APPROVED, MessageStatus.FAILED):
                session.delete(m)
        session.flush()
    pending = {
        m.contact_id
        for m in existing
        if not body.replace_existing and m.status != MessageStatus.SENT
    }

    contacts = session.exec(
        select(Contact).where(Contact.case_id == case_id, Contact.tier.in_(body.tiers))
    ).all()

    templates: dict[Tier, dict] = {}
    created, skipped = 0, []
    for c in contacts:
        if c.id in already_sent:
            skipped.append({"name": c.name, "reason": "already sent"})
            continue
        if c.id in skipped_by_family:
            skipped.append({"name": c.name, "reason": "you skipped them"})
            continue
        if c.id in pending:
            skipped.append({"name": c.name, "reason": "already has a draft"})
            continue
        if not c.phone or not c.phone.startswith("+"):
            skipped.append({"name": c.name, "reason": "no valid mobile number"})
            continue
        if c.tier not in templates:
            text, source = ai.draft_template(body.kind, c.tier, case, event, body.instructions)
            templates[c.tier] = {"template": text, "source": source}
        body_text = ai.fill(templates[c.tier]["template"], c, invite_link(event, c))
        session.add(Message(case_id=case_id, contact_id=c.id, kind=body.kind, body=body_text))
        created += 1
    session.commit()
    return {
        "created": created,
        "skipped": skipped,
        "templates": {t.value: v for t, v in templates.items()},
    }


@app.patch("/api/messages/{message_id}", response_model=Message)
def update_message(message_id: int, body: MessageUpdate, session: Session = Depends(get_session)):
    m = session.get(Message, message_id)
    if not m:
        raise HTTPException(404, "Message not found")
    if m.status == MessageStatus.SENT:
        raise HTTPException(409, "Already sent")
    if body.status == MessageStatus.SENT:
        raise HTTPException(422, "Use the send endpoint")
    data = body.model_dump(exclude_unset=True)
    if "body" in data and not data["body"].strip():
        raise HTTPException(422, "Message can't be empty")
    m.sqlmodel_update(data)
    session.add(m)
    session.commit()
    session.refresh(m)
    return m


@app.post("/api/cases/{case_id}/messages/approve-all")
def approve_all(case_id: int, kind: MessageKind, session: Session = Depends(get_session)):
    _case(session, case_id)
    msgs = session.exec(
        select(Message).where(
            Message.case_id == case_id, Message.kind == kind, Message.status == MessageStatus.DRAFT
        )
    ).all()
    for m in msgs:
        m.status = MessageStatus.APPROVED
        session.add(m)
    session.commit()
    return {"approved": len(msgs)}


@app.post("/api/cases/{case_id}/messages/send")
def send_approved(case_id: int, kind: MessageKind, session: Session = Depends(get_session)):
    """Send every APPROVED message of this kind. Drafts are never sent."""
    _case(session, case_id)
    rows = session.exec(
        select(Message, Contact)
        .join(Contact, Contact.id == Message.contact_id)
        .where(
            Message.case_id == case_id,
            Message.kind == kind,
            Message.status == MessageStatus.APPROVED,
        )
    ).all()
    sent, failed = 0, 0
    for m, c in rows:
        result = sms.send_sms(c.phone, m.body) if c.phone else sms.SendResult(False, error="No phone")
        if result.ok:
            m.status, m.sent_at, m.provider_id, m.error = MessageStatus.SENT, now(), result.provider_id, None
            sent += 1
        else:
            m.status, m.error = MessageStatus.FAILED, result.error
            failed += 1
        session.add(m)
        session.commit()  # commit each so a crash mid-batch never double-sends
    return {"sent": sent, "failed": failed, "mode": sms.mode()}


# ---------------- RSVPs ----------------

@app.get("/api/cases/{case_id}/rsvps")
def list_rsvps(case_id: int, session: Session = Depends(get_session)):
    _case(session, case_id)
    event = _event_for(session, case_id)
    if not event:
        return []
    return session.exec(select(RSVP).where(RSVP.event_id == event.id).order_by(RSVP.created_at.desc())).all()


# ---------------- Public (no login) ----------------

def _public_event(session: Session, slug: str) -> Event:
    event = session.exec(select(Event).where(Event.slug == slug)).first()
    if not event:
        raise HTTPException(404, "Event not found")
    return event


@app.get("/api/public/events/{slug}")
def public_event(slug: str, t: Optional[str] = None, session: Session = Depends(get_session)):
    event = _public_event(session, slug)
    case = session.get(Case, event.case_id)
    guest = None
    if t:
        c = session.exec(select(Contact).where(Contact.invite_token == t, Contact.case_id == case.id)).first()
        if c:
            prior = session.exec(select(RSVP).where(RSVP.event_id == event.id, RSVP.contact_id == c.id)).first()
            guest = {"name": c.name, "responded": prior is not None}
    return {
        "event": event.model_dump(exclude={"id", "case_id"}),
        "deceased_name": case.deceased_name,
        "preferred_name": case.preferred_name,
        "family_contact": case.organizer_name,
        "guest": guest,
    }


@app.post("/api/public/events/{slug}/rsvp", status_code=201)
def public_rsvp(slug: str, body: RSVPCreate, session: Session = Depends(get_session)):
    event = _public_event(session, slug)
    if not body.name.strip():
        raise HTTPException(422, "Please add your name")
    contact_id = None
    if body.token:
        c = session.exec(
            select(Contact).where(Contact.invite_token == body.token, Contact.case_id == event.case_id)
        ).first()
        contact_id = c.id if c else None
    # One response per invited guest: later responses replace earlier ones.
    rsvp = None
    if contact_id:
        rsvp = session.exec(select(RSVP).where(RSVP.event_id == event.id, RSVP.contact_id == contact_id)).first()
    data = body.model_dump(exclude={"token"})
    if rsvp:
        rsvp.sqlmodel_update(data)
    else:
        rsvp = RSVP(**data, event_id=event.id, contact_id=contact_id)
    session.add(rsvp)
    session.commit()
    return {"ok": True}


# ---------------------------------------------------------------- serve the built website (production / Hugging Face Space)
# In development the Vite dev server serves the frontend. In production, `npm run build` puts the site in
# frontend/dist (or FRONTEND_DIST), and the backend serves it from the same address as the API.
from fastapi.responses import FileResponse  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402

_dist = Path(os.getenv("FRONTEND_DIST") or Path(__file__).resolve().parents[2] / "frontend" / "dist")
if (_dist / "index.html").exists():
    if (_dist / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=_dist / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path.startswith("api/"):
            raise HTTPException(404, "Not found")
        f = (_dist / path).resolve()
        if path and f.is_file() and _dist.resolve() in f.parents:
            return FileResponse(f)  # logo files, favicon...
        return FileResponse(_dist / "index.html")  # every page route (/f/..., /ops...) loads the app