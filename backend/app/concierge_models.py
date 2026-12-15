"""Tables for the concierge MVP.

These live in new tables (nothing is added to the existing ones), so a
database created by the earlier prototype keeps working.

- FamilyAccess: the family's private link (and phone, for texting Sigrun).
- ChatMessage: the conversation between the family and Sigrun.
- ConciergeTask: one piece of work Sigrun does for the family. The team
  (you) reviews AI drafts and carries the work out.
- TimelineEvent: what the family sees on their page as "what Sigrun did".
"""

import secrets
from datetime import datetime
from typing import Any, Dict, Optional

from sqlalchemy import JSON, Column
from sqlmodel import Field, SQLModel

from .models import now


def family_token() -> str:
    return secrets.token_urlsafe(18)


# What a task can be about.
KINDS = ("find_service", "obituary", "notify", "tell_people", "visitation", "other")

# Task lifecycle. The family never sees the internal names, only FAMILY_LABEL.
STATUSES = ("new", "needs_review", "awaiting_family", "in_progress", "waiting", "done", "cancelled")
OPEN_STATUSES = ("new", "needs_review", "awaiting_family", "in_progress", "waiting")

FAMILY_LABEL = {
    "new": "Getting started",
    "needs_review": "Sigrun is working on it",
    "awaiting_family": "Needs your OK",
    "in_progress": "In progress",
    "waiting": "Waiting to hear back",
    "done": "Done",
    "cancelled": "Cancelled",
}

# What the team can ask the family for.
REQUEST_TYPES = ("choose_option", "approve_text", "provide_info", "confirm")


class FamilyAccess(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    case_id: int = Field(foreign_key="case.id", index=True, unique=True)
    token: str = Field(default_factory=family_token, index=True, unique=True)
    channel: str = "web"  # web | sms | both
    phone: Optional[str] = Field(default=None, index=True)  # E.164, for texting
    created_at: datetime = Field(default_factory=now)


class ChatMessage(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    case_id: int = Field(foreign_key="case.id", index=True)
    role: str  # family | sigrun | team
    body: str
    channel: str = "web"  # web | sms
    task_id: Optional[int] = Field(default=None, foreign_key="conciergetask.id")
    needs_attention: bool = False  # a family message the team hasn't seen yet
    created_at: datetime = Field(default_factory=now)


class ConciergeTask(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    case_id: int = Field(foreign_key="case.id", index=True)
    kind: str = "other"
    title: str
    summary: Optional[str] = None  # one line the family sees
    status: str = "new"
    due_date: Optional[str] = None  # ISO date
    # Working data: inputs, AI drafts, options, notes. Shape depends on kind.
    data: Dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))
    # The current question for the family, if any, and their answer.
    request: Optional[Dict[str, Any]] = Field(default=None, sa_column=Column(JSON))
    response: Optional[Dict[str, Any]] = Field(default=None, sa_column=Column(JSON))
    created_at: datetime = Field(default_factory=now)
    updated_at: datetime = Field(default_factory=now)


class TimelineEvent(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    case_id: int = Field(foreign_key="case.id", index=True)
    task_id: Optional[int] = Field(default=None, foreign_key="conciergetask.id")
    text: str
    actor: str = "sigrun"  # sigrun | family | team
    visible: bool = True  # shown on the family's page
    created_at: datetime = Field(default_factory=now)
