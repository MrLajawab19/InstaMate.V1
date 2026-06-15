"""
InstaMate — Accounts API
CRUD for Instagram accounts. Passwords encrypted before storage.
"""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.database import Account, Niche, get_db
from backend.modules.security import encrypt, decrypt
from backend.modules.logger import get_logger

router = APIRouter(prefix="/api/accounts", tags=["Accounts"])
log    = get_logger("routes.accounts")


# ── Pydantic Schemas ──────────────────────────────────────────────
class AccountCreate(BaseModel):
    username:  str
    email:     str
    password:  str
    niche_id:  int
    notes:     Optional[str] = None


class AccountUpdate(BaseModel):
    status:    Optional[str] = None
    is_active: Optional[int] = None
    notes:     Optional[str] = None


class AccountOut(BaseModel):
    id:                     int
    username:               str
    email:                  str
    niche_id:               int
    niche_name:             str
    status:                 str
    follower_count:         int
    following_count:        int
    posts_count:            int
    avg_engagement_rate:    float
    last_post_at:           Optional[datetime]
    action_block_count:     int
    action_block_resume_at: Optional[datetime]
    is_active:              int
    notes:                  Optional[str]
    created_at:             datetime

    model_config = {"from_attributes": True}


# ── Routes ────────────────────────────────────────────────────────
@router.get("/", response_model=list[AccountOut])
def list_accounts(db: Session = Depends(get_db)):
    """List all accounts with their niche names."""
    accounts = db.query(Account).order_by(Account.niche_id, Account.username).all()
    result = []
    for acc in accounts:
        niche = db.query(Niche).filter_by(id=acc.niche_id).first()
        result.append({
            **{c.name: getattr(acc, c.name) for c in Account.__table__.columns},
            "niche_name": niche.name if niche else "Unknown",
        })
    return result


@router.get("/{account_id}", response_model=AccountOut)
def get_account(account_id: int, db: Session = Depends(get_db)):
    acc = db.query(Account).filter_by(id=account_id).first()
    if not acc:
        raise HTTPException(status_code=404, detail="Account not found")
    niche = db.query(Niche).filter_by(id=acc.niche_id).first()
    return {**{c.name: getattr(acc, c.name) for c in Account.__table__.columns},
            "niche_name": niche.name if niche else "Unknown"}


@router.post("/", response_model=AccountOut, status_code=status.HTTP_201_CREATED)
def create_account(data: AccountCreate, db: Session = Depends(get_db)):
    # Check niche exists
    niche = db.query(Niche).filter_by(id=data.niche_id).first()
    if not niche:
        raise HTTPException(status_code=400, detail=f"Niche {data.niche_id} not found")

    # Check username unique
    if db.query(Account).filter_by(username=data.username).first():
        raise HTTPException(status_code=400, detail=f"Account @{data.username} already exists")

    acc = Account(
        username=data.username,
        email=data.email,
        password_encrypted=encrypt(data.password),
        niche_id=data.niche_id,
        notes=data.notes,
    )
    db.add(acc)
    db.commit()
    db.refresh(acc)
    log.info(f"Account created: @{acc.username} → niche {niche.name}")
    return {**{c.name: getattr(acc, c.name) for c in Account.__table__.columns},
            "niche_name": niche.name}


@router.put("/{account_id}", response_model=AccountOut)
def update_account(account_id: int, data: AccountUpdate, db: Session = Depends(get_db)):
    acc = db.query(Account).filter_by(id=account_id).first()
    if not acc:
        raise HTTPException(status_code=404, detail="Account not found")
    if data.status is not None:
        acc.status = data.status
    if data.is_active is not None:
        acc.is_active = data.is_active
    if data.notes is not None:
        acc.notes = data.notes
    db.commit()
    db.refresh(acc)
    niche = db.query(Niche).filter_by(id=acc.niche_id).first()
    return {**{c.name: getattr(acc, c.name) for c in Account.__table__.columns},
            "niche_name": niche.name if niche else "Unknown"}


@router.delete("/{account_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_account(account_id: int, db: Session = Depends(get_db)):
    acc = db.query(Account).filter_by(id=account_id).first()
    if not acc:
        raise HTTPException(status_code=404, detail="Account not found")
    db.delete(acc)
    db.commit()
    log.info(f"Account deleted: @{acc.username}")
