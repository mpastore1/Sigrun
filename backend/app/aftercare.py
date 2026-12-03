"""Paperwork (death certificate, will, lawyer) and online accounts."""

from typing import List

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select

from . import ai
from .catalog import (
    FIND_MORE_TIPS,
    GOOD_PRACTICE,
    ONTARIO_PAPERWORK,
    PAPERWORK_KEYS,
    PLATFORM_BY_KEY,
    PLATFORMS,
    Platform,
)
from .db import get_session
from .models import (
    Case,
    EstateIntake,
    EstateUpsert,
    OnlineAccount,
    OnlineAccountCreate,
    OnlineAccountUpdate,
    PaperworkTask,
    PaperworkUpdate,
    TaskStatus,
    now,
)

router = APIRouter(prefix="/api")


def _case(session: Session, case_id: int) -> Case:
    case = session.get(Case, case_id)
    if not case:
        raise HTTPException(404, "Case not found")
    return case


# ---------------- Reference content ----------------

@router.get("/catalog/platforms", response_model=List[Platform])
def platforms():
    return PLATFORMS


@router.get("/catalog/tips")
def tips():
    return {"find_more": FIND_MORE_TIPS, "good_practice": GOOD_PRACTICE}


# ---------------- Paperwork ----------------

@router.get("/cases/{case_id}/paperwork")
def list_paperwork(case_id: int, session: Session = Depends(get_session)):
    _case(session, case_id)
    saved = {t.key: t for t in session.exec(select(PaperworkTask).where(PaperworkTask.case_id == case_id)).all()}
    out = []
    for step in ONTARIO_PAPERWORK:
        t = saved.get(step.key)
        out.append({
            **step.model_dump(),
            "status": t.status if t else TaskStatus.TODO,
            "notes": t.notes if t else None,
        })
    return out


@router.patch("/cases/{case_id}/paperwork/{key}")
def update_paperwork(case_id: int, key: str, body: PaperworkUpdate, session: Session = Depends(get_session)):
    _case(session, case_id)
    if key not in PAPERWORK_KEYS:
        raise HTTPException(404, "Unknown step")
    t = session.exec(
        select(PaperworkTask).where(PaperworkTask.case_id == case_id, PaperworkTask.key == key)
    ).first() or PaperworkTask(case_id=case_id, key=key)
    t.sqlmodel_update(body.model_dump(exclude_unset=True))
    t.updated_at = now()
    session.add(t)
    session.commit()
    session.refresh(t)
    return t


# ---------------- Estate intake + lawyer email ----------------

def _estate(session: Session, case_id: int):
    return session.exec(select(EstateIntake).where(EstateIntake.case_id == case_id)).first()


@router.get("/cases/{case_id}/estate")
def get_estate(case_id: int, session: Session = Depends(get_session)):
    _case(session, case_id)
    return _estate(session, case_id)


@router.put("/cases/{case_id}/estate")
def save_estate(case_id: int, body: EstateUpsert, session: Session = Depends(get_session)):
    _case(session, case_id)
    e = _estate(session, case_id) or EstateIntake(case_id=case_id)
    e.sqlmodel_update(body.model_dump())
    e.updated_at = now()
    session.add(e)
    session.commit()
    session.refresh(e)
    return e


@router.post("/cases/{case_id}/estate/lawyer-email")
def lawyer_email(case_id: int, session: Session = Depends(get_session)):
    case = _case(session, case_id)
    estate = _estate(session, case_id)
    subject, body, source = ai.draft_lawyer_email(case, estate)
    return {"to": estate.lawyer_email if estate else None, "subject": subject, "body": body, "source": source}


# ---------------- Online accounts ----------------

@router.get("/cases/{case_id}/accounts", response_model=List[OnlineAccount])
def list_accounts(case_id: int, session: Session = Depends(get_session)):
    _case(session, case_id)
    return session.exec(
        select(OnlineAccount).where(OnlineAccount.case_id == case_id).order_by(OnlineAccount.created_at)
    ).all()


@router.post("/cases/{case_id}/accounts", response_model=OnlineAccount, status_code=201)
def add_account(case_id: int, body: OnlineAccountCreate, session: Session = Depends(get_session)):
    _case(session, case_id)
    if body.platform:
        p = PLATFORM_BY_KEY.get(body.platform)
        if not p:
            raise HTTPException(404, "Unknown platform")
        dup = session.exec(
            select(OnlineAccount).where(OnlineAccount.case_id == case_id, OnlineAccount.platform == p.key)
        ).first()
        if dup:
            raise HTTPException(409, f"{p.name} is already on the list")
        name = p.name
    else:
        name = (body.name or "").strip()
        if not name:
            raise HTTPException(422, "Give the account a name")
    acct = OnlineAccount(case_id=case_id, platform=body.platform, name=name, handle=body.handle)
    session.add(acct)
    session.commit()
    session.refresh(acct)
    return acct


@router.patch("/accounts/{account_id}", response_model=OnlineAccount)
def update_account(account_id: int, body: OnlineAccountUpdate, session: Session = Depends(get_session)):
    a = session.get(OnlineAccount, account_id)
    if not a:
        raise HTTPException(404, "Account not found")
    a.sqlmodel_update(body.model_dump(exclude_unset=True))
    session.add(a)
    session.commit()
    session.refresh(a)
    return a


@router.delete("/accounts/{account_id}", status_code=204)
def delete_account(account_id: int, session: Session = Depends(get_session)):
    a = session.get(OnlineAccount, account_id)
    if not a:
        raise HTTPException(404, "Account not found")
    session.delete(a)
    session.commit()
