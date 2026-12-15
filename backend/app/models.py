"""Database models for Sigrun.

A Case is one person who has died and the family member organizing things.
Everything else (contacts, the event, messages, RSVPs) hangs off a Case.
"""

import secrets
from datetime import datetime, timezone
from enum import Enum
from typing import Optional

from sqlmodel import Field, SQLModel


def now() -> datetime:
    return datetime.now(timezone.utc)


def token(n: int = 8) -> str:
    return secrets.token_urlsafe(n)


class Tier(int, Enum):
    """How close someone was. Drives who hears first and how."""

    INNER = 1  # immediate family: a person should call them
    CLOSE = 2  # close friends & relatives: personal text
    WIDER = 3  # colleagues, neighbours, community: broader notice


class MessageKind(str, Enum):
    DEATH_NOTICE = "death_notice"
    INVITATION = "invitation"


class MessageStatus(str, Enum):
    DRAFT = "draft"
    APPROVED = "approved"
    SKIPPED = "skipped"
    SENT = "sent"
    FAILED = "failed"


class Attending(str, Enum):
    YES = "yes"
    NO = "no"
    MAYBE = "maybe"


# ---------- Case ----------

class CaseBase(SQLModel):
    deceased_name: str
    preferred_name: Optional[str] = None  # what people called them, e.g. "Grandma Rose"
    date_of_death: Optional[str] = None  # ISO date
    organizer_name: str
    organizer_phone: Optional[str] = None
    about: Optional[str] = None  # a few words about the person, used to warm up drafts


class Case(CaseBase, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=now)


class CaseCreate(CaseBase):
    pass


class CaseUpdate(SQLModel):
    deceased_name: Optional[str] = None
    preferred_name: Optional[str] = None
    date_of_death: Optional[str] = None
    organizer_name: Optional[str] = None
    organizer_phone: Optional[str] = None
    about: Optional[str] = None


# ---------- Contact ----------

class ContactBase(SQLModel):
    name: str
    phone: Optional[str] = None
    email: Optional[str] = None
    relationship: Optional[str] = None  # "sister", "work friend", ...
    tier: Tier = Tier.CLOSE
    notes: Optional[str] = None


class Contact(ContactBase, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    case_id: int = Field(foreign_key="case.id", index=True)
    called: bool = False  # for tier 1: has a family member phoned them?
    invite_token: str = Field(default_factory=token, index=True, unique=True)
    created_at: datetime = Field(default_factory=now)


class ContactCreate(ContactBase):
    pass


class ContactUpdate(SQLModel):
    name: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    relationship: Optional[str] = None
    tier: Optional[Tier] = None
    notes: Optional[str] = None
    called: Optional[bool] = None


class ContactImport(SQLModel):
    csv: str  # lines of: name, phone, relationship, tier


# ---------- Event (the viewing) ----------

class EventBase(SQLModel):
    title: str = "Visitation"
    starts_at: Optional[str] = None  # ISO datetime, local time
    ends_at: Optional[str] = None
    venue_name: Optional[str] = None
    address: Optional[str] = None
    livestream_url: Optional[str] = None
    obituary_url: Optional[str] = None
    details: Optional[str] = None  # flowers, donations in lieu, dress, parking...


class Event(EventBase, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    case_id: int = Field(foreign_key="case.id", index=True, unique=True)
    slug: str = Field(default_factory=lambda: token(6), index=True, unique=True)


class EventUpsert(EventBase):
    pass


# ---------- Message ----------

class Message(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    case_id: int = Field(foreign_key="case.id", index=True)
    contact_id: int = Field(foreign_key="contact.id", index=True)
    kind: MessageKind
    body: str
    status: MessageStatus = MessageStatus.DRAFT
    error: Optional[str] = None
    provider_id: Optional[str] = None
    created_at: datetime = Field(default_factory=now)
    sent_at: Optional[datetime] = None


class MessageUpdate(SQLModel):
    body: Optional[str] = None
    status: Optional[MessageStatus] = None


class DraftRequest(SQLModel):
    kind: MessageKind
    tiers: list[Tier] = [Tier.CLOSE, Tier.WIDER]
    instructions: Optional[str] = None  # e.g. "keep it short, mention she loved her garden"
    replace_existing: bool = True  # drop unsent drafts of the same kind first


# ---------- RSVP / condolence ----------

class RSVPBase(SQLModel):
    name: str
    attending: Attending = Attending.YES
    party_size: int = Field(default=1, ge=0, le=20)
    note: Optional[str] = None  # condolence message to the family


class RSVP(RSVPBase, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    event_id: int = Field(foreign_key="event.id", index=True)
    contact_id: Optional[int] = Field(default=None, foreign_key="contact.id")
    created_at: datetime = Field(default_factory=now)


class RSVPCreate(RSVPBase):
    token: Optional[str] = None  # personal invite token, if they came from a text


# ---------- Paperwork (death certificate, will, lawyer) ----------

class TaskStatus(str, Enum):
    TODO = "todo"
    IN_PROGRESS = "in_progress"
    DONE = "done"
    NOT_NEEDED = "not_needed"


class PaperworkTask(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    case_id: int = Field(foreign_key="case.id", index=True)
    key: str  # matches catalog.ONTARIO_PAPERWORK
    status: TaskStatus = TaskStatus.TODO
    notes: Optional[str] = None
    updated_at: datetime = Field(default_factory=now)


class PaperworkUpdate(SQLModel):
    status: Optional[TaskStatus] = None
    notes: Optional[str] = None


class EstateBase(SQLModel):
    has_will: Optional[str] = None  # "yes" / "no" / "unsure"
    will_location: Optional[str] = None
    executor_name: Optional[str] = None
    executor_phone: Optional[str] = None
    owned_home: Optional[str] = None  # "yes" / "no" / "unsure"
    assets: Optional[str] = None  # bank accounts, investments, pensions, vehicles... in their words
    debts: Optional[str] = None
    questions: Optional[str] = None  # what the family wants to ask
    lawyer_name: Optional[str] = None
    lawyer_email: Optional[str] = None


class EstateIntake(EstateBase, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    case_id: int = Field(foreign_key="case.id", index=True, unique=True)
    updated_at: datetime = Field(default_factory=now)


class EstateUpsert(EstateBase):
    pass


# ---------- Online accounts ----------

class AccountAction(str, Enum):
    UNDECIDED = "undecided"
    MEMORIALIZE = "memorialize"
    CLOSE = "close"
    DOWNLOAD_FIRST = "download_first"
    LEAVE = "leave"


class OnlineAccount(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    case_id: int = Field(foreign_key="case.id", index=True)
    platform: Optional[str] = None  # catalog key, or None for a custom account
    name: str  # display name ("Facebook", or "Netflix" for custom)
    handle: Optional[str] = None  # username / email / profile link
    action: AccountAction = AccountAction.UNDECIDED
    status: TaskStatus = TaskStatus.TODO
    notes: Optional[str] = None
    created_at: datetime = Field(default_factory=now)


class OnlineAccountCreate(SQLModel):
    platform: Optional[str] = None
    name: Optional[str] = None
    handle: Optional[str] = None


class OnlineAccountUpdate(SQLModel):
    handle: Optional[str] = None
    action: Optional[AccountAction] = None
    status: Optional[TaskStatus] = None
    notes: Optional[str] = None
