"""虚拟账号 API。"""
from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Account

router = APIRouter(prefix="/api/accounts", tags=["accounts"])


class AccountIn(BaseModel):
    name: str
    description: Optional[str] = None
    initial_cash: float = Field(100000, gt=0)
    commission: float = Field(0.0003, ge=0)
    slippage: float = Field(0.001, ge=0)
    stamp_tax: float = Field(0.001, ge=0)
    max_positions: int = Field(10, ge=1)
    max_position_pct: float = Field(0.3, gt=0, le=1)
    color: str = "#60a5fa"


class AccountOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    description: Optional[str] = None
    initial_cash: float
    commission: float
    slippage: float
    stamp_tax: float
    max_positions: int
    max_position_pct: float
    color: str


@router.get("/", response_model=List[AccountOut])
def list_accounts(db: Session = Depends(get_db)):
    return db.query(Account).order_by(Account.id.asc()).all()


@router.post("/", response_model=AccountOut)
def create_account(req: AccountIn, db: Session = Depends(get_db)):
    a = Account(**req.model_dump())
    db.add(a); db.commit(); db.refresh(a)
    return a


@router.put("/{aid}", response_model=AccountOut)
def update_account(aid: int, req: AccountIn, db: Session = Depends(get_db)):
    a = db.query(Account).filter(Account.id == aid).first()
    if not a: raise HTTPException(404, "not found")
    for k, v in req.model_dump().items():
        setattr(a, k, v)
    db.commit(); db.refresh(a)
    return a


@router.delete("/{aid}")
def delete_account(aid: int, db: Session = Depends(get_db)):
    a = db.query(Account).filter(Account.id == aid).first()
    if not a: raise HTTPException(404, "not found")
    db.delete(a); db.commit()
    return {"success": True}
