from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Literal
from pydantic import BaseModel, Field
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, update
from sqlalchemy.orm import Session
from backend.app.database import get_db
from backend.app.authorization import require_permission
from backend.app.models import AccountsPayable, Supplier, User
from backend.app.security import get_current_user

router = APIRouter(prefix="/api/finance/payables", tags=["finance"])

class PayableCreate(BaseModel):
    supplier_id: int = Field(gt=0)
    description: str = Field(min_length=1, max_length=240)
    document_number: str | None = Field(default=None, max_length=80)
    amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    due_date: date
    notes: str | None = Field(default=None, max_length=500)


class PayablePayment(BaseModel):
    payment_method: str = Field(min_length=1, max_length=40)

def _read(item: AccountsPayable):
    return {
        "id": item.id, "supplier_id": item.supplier_id, "supplier_name": item.supplier_name,
        "description": item.description, "document_number": item.document_number,
        "amount": str(item.amount), "due_date": item.due_date.isoformat(),
        "status": item.status, "paid_at": item.paid_at, "payment_method": item.payment_method,
        "notes": item.notes, "created_by": item.created_by, "created_at": item.created_at,
        "paid_by": item.paid_by,
    }

@router.post("", status_code=201)
def create_payable(payload: PayableCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    require_permission(user, db, "payable.create", target_type="payable")
    supplier = db.scalar(select(Supplier).where(
        Supplier.id == payload.supplier_id, Supplier.company_id == user.company_id,
        Supplier.active.is_(True)
    ))
    if supplier is None:
        raise HTTPException(status_code=404, detail="Fornecedor não encontrado nesta empresa.")
    item = AccountsPayable(
        company_id=user.company_id, supplier_id=supplier.id, supplier_name=supplier.name,
        description=payload.description.strip(), document_number=payload.document_number,
        amount=payload.amount, due_date=payload.due_date, notes=payload.notes,
        created_by=user.username, status="OPEN"
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return _read(item)

@router.get("")
def list_payables(status: Literal["OPEN", "PAID", "CANCELLED"] | None = None,
                  due_from: date | None = None, due_to: date | None = None,
                  user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    require_permission(user, db, "payable.read", target_type="payable")
    if due_from and due_to and due_from > due_to:
        raise HTTPException(status_code=422, detail="Data inicial maior que data final.")
    filters = [AccountsPayable.company_id == user.company_id]
    if status:
        filters.append(AccountsPayable.status == status)
    if due_from:
        filters.append(AccountsPayable.due_date >= due_from)
    if due_to:
        filters.append(AccountsPayable.due_date <= due_to)
    rows = db.scalars(select(AccountsPayable).where(*filters).order_by(
        AccountsPayable.due_date, AccountsPayable.id
    ))
    return [_read(item) for item in rows]

@router.post("/{payable_id}/pay")
def pay_payable(payable_id: int, payload: PayablePayment,
                user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    require_permission(user, db, "payable.pay", target_type="payable", target_id=str(payable_id))
    method = payload.payment_method.strip()
    if not method:
        raise HTTPException(status_code=422, detail="Informe a forma de pagamento.")
    result = db.execute(
        update(AccountsPayable)
        .where(
            AccountsPayable.id == payable_id,
            AccountsPayable.company_id == user.company_id,
            AccountsPayable.status == "OPEN",
        )
        .values(
            status="PAID",
            paid_at=datetime.now(timezone.utc),
            payment_method=method,
            paid_by=user.username,
        )
    )
    if result.rowcount != 1:
        exists = db.scalar(select(AccountsPayable.id).where(
            AccountsPayable.id == payable_id,
            AccountsPayable.company_id == user.company_id,
        ))
        db.rollback()
        if exists is None:
            raise HTTPException(status_code=404, detail="Título não encontrado.")
        raise HTTPException(status_code=409, detail="Somente títulos em aberto podem ser pagos.")
    db.commit()
    item = db.scalar(select(AccountsPayable).where(
        AccountsPayable.id == payable_id, AccountsPayable.company_id == user.company_id
    ))
    return _read(item)

@router.post("/{payable_id}/cancel")
def cancel_payable(payable_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    require_permission(user, db, "payable.cancel", target_type="payable", target_id=str(payable_id))
    result = db.execute(
        update(AccountsPayable)
        .where(
            AccountsPayable.id == payable_id,
            AccountsPayable.company_id == user.company_id,
            AccountsPayable.status == "OPEN",
        )
        .values(status="CANCELLED")
    )
    if result.rowcount != 1:
        exists = db.scalar(select(AccountsPayable.id).where(
            AccountsPayable.id == payable_id,
            AccountsPayable.company_id == user.company_id,
        ))
        db.rollback()
        if exists is None:
            raise HTTPException(status_code=404, detail="Título não encontrado.")
        raise HTTPException(status_code=409, detail="Somente títulos em aberto podem ser cancelados.")
    db.commit()
    item = db.scalar(select(AccountsPayable).where(
        AccountsPayable.id == payable_id, AccountsPayable.company_id == user.company_id
    ))
    return _read(item)
