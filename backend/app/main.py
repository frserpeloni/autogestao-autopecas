import os
from pathlib import Path
from decimal import Decimal, ROUND_HALF_UP
from datetime import date, datetime, time, timedelta, timezone
from fastapi import Depends, FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from backend.app.database import Base, engine, get_db
from backend.app.models import CashMovement, CashRegister, InventoryMovement, Product, Purchase, PurchaseAudit, PurchaseItem, Sale, SaleItem, SalePayment, Supplier, User, UserBranchAccess, VehicleApplication
from backend.app.schemas import CashMovementCreate, CashRegisterOpen, DiscountLimitUpdate, InventoryMovementCreate, InventoryMovementRead, LoginRequest, ProductCreate, ProductRead, ProductStockRead, PurchaseCreate, PurchaseRead, PurchaseUpdate, SaleCreate, SupplierCreate, SupplierRead, TokenRead, VehicleApplicationCreate, VehicleApplicationRead
from backend.app.security import bearer, get_authenticated_user, get_current_user, issue_token, revoke_session, verify_password
from backend.app.finance import router as finance_router
from backend.app.organization import router as organization_router

app = FastAPI(title="SERMAX AUTOGESTÃO API", version="0.3.0")
app.include_router(finance_router)
app.include_router(organization_router)

@app.on_event("startup")
def create_development_tables():
    environment = os.getenv("AUTOGESTAO_ENV", "development").lower()
    auto_create = os.getenv("AUTOGESTAO_AUTO_CREATE_SCHEMA")

    if environment not in {"development", "test"}:
        if auto_create and auto_create.lower() == "true":
            raise RuntimeError(
                "AUTOGESTAO_AUTO_CREATE_SCHEMA não é permitido fora de development/test."
            )
        return

    if auto_create is None or auto_create.lower() == "true":
        Base.metadata.create_all(bind=engine)

@app.get("/health")
def health():
    return {"status": "ok", "service": "autogestao-api"}

@app.post("/api/auth/login", response_model=TokenRead)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.company_id == payload.company_id, User.username == payload.username, User.active.is_(True)))
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Usuário ou senha inválidos.")
    access_token = issue_token(user, db)
    db.commit()
    return TokenRead(access_token=access_token, expires_in=3600)



@app.post("/api/auth/logout")
def logout(
    credentials=Depends(bearer),
    user: User = Depends(get_authenticated_user),
    db: Session = Depends(get_db),
):
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(status_code=401, detail="Autenticação necessária.")
    revoke_session(credentials.credentials, db, user)
    return {"status": "revoked"}


@app.get("/api/users/discount-limits")
def list_discount_limits(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if user.role not in ("admin", "owner"):
        raise HTTPException(status_code=403, detail="Somente administrador ou proprietário pode consultar limites de desconto.")
    users = db.scalars(select(User).where(User.company_id == user.company_id).order_by(User.username))
    return [{"id": item.id, "username": item.username, "role": item.role,
             "discount_limit_pct": str(item.discount_limit_pct), "active": item.active}
            for item in users]


@app.patch("/api/users/{user_id}/discount-limit")
def update_discount_limit(user_id: int, payload: DiscountLimitUpdate,
                          user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if user.role not in ("admin", "owner"):
        raise HTTPException(status_code=403, detail="Somente administrador ou proprietário pode alterar limites de desconto.")
    target = db.scalar(select(User).where(User.id == user_id, User.company_id == user.company_id))
    if target is None:
        raise HTTPException(status_code=404, detail="Funcionário não encontrado nesta empresa.")
    target.discount_limit_pct = payload.discount_limit_pct
    db.commit()
    db.refresh(target)
    return {"id": target.id, "username": target.username,
            "discount_limit_pct": str(target.discount_limit_pct)}


@app.post("/api/products", response_model=ProductRead, status_code=201)
def create_product(payload: ProductCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    product = Product(company_id=user.company_id, **payload.model_dump())
    db.add(product)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="SKU já cadastrado nesta empresa.")
    db.refresh(product)
    return product

@app.get("/api/products", response_model=list[ProductRead])
def list_products(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return list(db.scalars(select(Product).where(Product.company_id == user.company_id).order_by(Product.id)))

@app.get("/api/products/{product_id}", response_model=ProductRead)
def get_product(product_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    product = db.scalar(select(Product).where(Product.id == product_id, Product.company_id == user.company_id))
    if product is None:
        raise HTTPException(status_code=404, detail="Produto não encontrado.")
    return product

@app.post("/api/products/{product_id}/applications", response_model=VehicleApplicationRead, status_code=201)
def add_application(product_id: int, payload: VehicleApplicationCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    product = db.scalar(select(Product).where(Product.id == product_id, Product.company_id == user.company_id))
    if product is None:
        raise HTTPException(status_code=404, detail="Produto não encontrado.")
    application = VehicleApplication(company_id=user.company_id, product_id=product_id, **payload.model_dump())
    db.add(application)
    db.commit()
    db.refresh(application)
    return application

@app.get("/api/products/{product_id}/applications", response_model=list[VehicleApplicationRead])
def list_applications(product_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    product = db.scalar(select(Product).where(Product.id == product_id, Product.company_id == user.company_id))
    if product is None:
        raise HTTPException(status_code=404, detail="Produto não encontrado.")
    return list(db.scalars(select(VehicleApplication).where(VehicleApplication.company_id == user.company_id, VehicleApplication.product_id == product_id).order_by(VehicleApplication.id)))

@app.post("/api/products/{product_id}/inventory/movements", response_model=InventoryMovementRead, status_code=201)
def create_inventory_movement(product_id: int, payload: InventoryMovementCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    # Acquire a write lock on the product row before reading its ledger.
    # UPDATE ... SET id=id serializes concurrent movements in SQLite and
    # retains row-level locking semantics in PostgreSQL.
    locked = db.execute(
        update(Product)
        .where(Product.id == product_id, Product.company_id == user.company_id)
        .values(id=Product.id)
        .execution_options(synchronize_session=False)
    )
    if locked.rowcount != 1:
        db.rollback()
        raise HTTPException(status_code=404, detail="Produto não encontrado.")
    product = db.scalar(select(Product).where(
        Product.id == product_id,
        Product.company_id == user.company_id
    ))
    movements = list(db.scalars(select(InventoryMovement).where(
        InventoryMovement.company_id == user.company_id,
        InventoryMovement.product_id == product_id
    )))
    current = sum((m.quantity if m.direction == "IN" else -m.quantity for m in movements), Decimal("0"))
    if payload.direction == "OUT" and payload.quantity > current:
        raise HTTPException(status_code=409, detail="Estoque insuficiente para esta saída.")
    movement = InventoryMovement(
        company_id=user.company_id,
        branch_id=getattr(user, "operational_branch_id", None),
        pos_id=getattr(user, "operational_pos_id", None),
        product_id=product_id,
        created_by=user.username,
        **payload.model_dump()
    )
    db.add(movement)
    db.commit()
    db.refresh(movement)
    return movement

@app.get("/api/products/{product_id}/stock", response_model=ProductStockRead)
def get_product_stock(product_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    product = db.scalar(select(Product).where(Product.id == product_id, Product.company_id == user.company_id))
    if product is None:
        raise HTTPException(status_code=404, detail="Produto não encontrado.")
    movements = list(db.scalars(select(InventoryMovement).where(
        InventoryMovement.company_id == user.company_id,
        InventoryMovement.product_id == product_id
    )))
    current = sum((m.quantity if m.direction == "IN" else -m.quantity for m in movements), Decimal("0"))
    return ProductStockRead(product_id=product.id, sku=product.sku, description=product.description, unit=product.unit, quantity=current)

@app.get("/api/products/{product_id}/inventory/movements", response_model=list[InventoryMovementRead])
def list_inventory_movements(product_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    product = db.scalar(select(Product).where(Product.id == product_id, Product.company_id == user.company_id))
    if product is None:
        raise HTTPException(status_code=404, detail="Produto não encontrado.")
    return list(db.scalars(select(InventoryMovement).where(
        InventoryMovement.company_id == user.company_id,
        InventoryMovement.product_id == product_id
    ).order_by(InventoryMovement.id)))


@app.post("/api/suppliers", response_model=SupplierRead, status_code=201)
def create_supplier(payload: SupplierCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    supplier = Supplier(company_id=user.company_id, **payload.model_dump())
    db.add(supplier)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Fornecedor já cadastrado nesta empresa.")
    db.refresh(supplier)
    return supplier

@app.get("/api/suppliers", response_model=list[SupplierRead])
def list_suppliers(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return list(db.scalars(select(Supplier).where(
        Supplier.company_id == user.company_id,
        Supplier.active.is_(True)
    ).order_by(Supplier.name)))

def _purchase_payload(purchase: Purchase, db: Session):
    items = list(db.scalars(select(PurchaseItem).where(
        PurchaseItem.company_id == purchase.company_id,
        PurchaseItem.purchase_id == purchase.id
    ).order_by(PurchaseItem.id)))
    return {
        "id": purchase.id,
        "supplier_id": purchase.supplier_id,
        "number": purchase.number,
        "status": purchase.status,
        "notes": purchase.notes,
        "created_by": purchase.created_by,
        "received_by": purchase.received_by,
        "created_at": purchase.created_at,
        "received_at": purchase.received_at,
        "items": items,
    }

@app.post("/api/purchases", response_model=PurchaseRead, status_code=201)
def create_purchase(payload: PurchaseCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    supplier = db.scalar(select(Supplier).where(
        Supplier.id == payload.supplier_id,
        Supplier.company_id == user.company_id,
        Supplier.active.is_(True)
    ))
    if supplier is None:
        raise HTTPException(status_code=404, detail="Fornecedor não encontrado.")
    product_ids = {item.product_id for item in payload.items}
    products = list(db.scalars(select(Product).where(
        Product.company_id == user.company_id,
        Product.id.in_(product_ids),
        Product.active.is_(True)
    )))
    if {product.id for product in products} != product_ids:
        raise HTTPException(status_code=404, detail="Um ou mais produtos não foram encontrados nesta empresa.")
    purchase = Purchase(
        company_id=user.company_id,
        supplier_id=supplier.id,
        number=payload.number,
        notes=payload.notes,
        created_by=user.username,
        status="OPEN",
    )
    db.add(purchase)
    try:
        db.flush()
        for item in payload.items:
            db.add(PurchaseItem(
                company_id=user.company_id,
                purchase_id=purchase.id,
                product_id=item.product_id,
                quantity=item.quantity,
                unit_cost=item.unit_cost,
            ))
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Número de compra já cadastrado nesta empresa.")
    db.refresh(purchase)
    return _purchase_payload(purchase, db)


@app.get("/api/purchases", response_model=list[PurchaseRead])
def list_purchases(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    purchases = list(db.scalars(select(Purchase).where(
        Purchase.company_id == user.company_id
    ).order_by(Purchase.id.desc())))
    return [_purchase_payload(purchase, db) for purchase in purchases]


@app.get("/api/purchases/{purchase_id}", response_model=PurchaseRead)
def get_purchase(purchase_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    purchase = db.scalar(select(Purchase).where(
        Purchase.id == purchase_id,
        Purchase.company_id == user.company_id
    ))
    if purchase is None:
        raise HTTPException(status_code=404, detail="Compra não encontrada.")
    return _purchase_payload(purchase, db)

@app.post("/api/purchases/{purchase_id}/receive", response_model=PurchaseRead)
def receive_purchase(purchase_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    purchase = db.scalar(select(Purchase).where(
        Purchase.id == purchase_id,
        Purchase.company_id == user.company_id
    ))
    if purchase is None:
        raise HTTPException(status_code=404, detail="Compra não encontrada.")

    # A atualização condicional é o bloqueio de idempotência.
    # Funciona também em SQLite, onde SELECT FOR UPDATE não bloqueia linhas.
    from sqlalchemy import update
    claim = db.execute(
        update(Purchase)
        .where(
            Purchase.id == purchase_id,
            Purchase.company_id == user.company_id,
            Purchase.status == "OPEN",
        )
        .values(status="RECEIVING")
        .execution_options(synchronize_session=False)
    )
    if claim.rowcount != 1:
        db.rollback()
        raise HTTPException(status_code=409, detail="Esta compra já foi recebida ou está em processamento.")

    try:
        items = list(db.scalars(select(PurchaseItem).where(
            PurchaseItem.company_id == user.company_id,
            PurchaseItem.purchase_id == purchase.id
        ).order_by(PurchaseItem.id)))
        if not items:
            db.rollback()
            raise HTTPException(status_code=409, detail="Compra sem itens para receber.")

        for item in items:
            db.add(InventoryMovement(
                company_id=user.company_id,
                branch_id=getattr(user, "operational_branch_id", None),
                pos_id=getattr(user, "operational_pos_id", None),
                product_id=item.product_id,
                direction="IN",
                quantity=item.quantity,
                unit_cost=item.unit_cost,
                reference=f"COMPRA:{purchase.number}",
                notes=f"Recebimento do fornecedor {purchase.supplier_id}",
                created_by=user.username,
            ))

        from datetime import datetime, timezone
        purchase.status = "RECEIVED"
        purchase.received_by = user.username
        purchase.received_at = datetime.now(timezone.utc)
        db.commit()
    except Exception:
        db.rollback()
        raise

    db.refresh(purchase)
    return _purchase_payload(purchase, db)


def _purchase_audit_snapshot(purchase: Purchase, items: list[PurchaseItem]):
    return {
        "supplier_id": purchase.supplier_id,
        "number": purchase.number,
        "notes": purchase.notes,
        "status": purchase.status,
        "items": [
            {"product_id": item.product_id, "quantity": str(item.quantity), "unit_cost": str(item.unit_cost)}
            for item in items
        ],
    }


@app.put("/api/purchases/{purchase_id}", response_model=PurchaseRead)
def update_purchase(purchase_id: int, payload: PurchaseUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    # A troca condicional OPEN -> EDITING impede disputa com recebimento/cancelamento.
    claim = db.execute(
        update(Purchase)
        .where(Purchase.id == purchase_id, Purchase.company_id == user.company_id, Purchase.status == "OPEN")
        .values(status="EDITING")
        .execution_options(synchronize_session=False)
    )
    if claim.rowcount != 1:
        db.rollback()
        exists = db.scalar(select(Purchase.id).where(Purchase.id == purchase_id, Purchase.company_id == user.company_id))
        if exists is None:
            raise HTTPException(status_code=404, detail="Compra não encontrada.")
        raise HTTPException(status_code=409, detail="Somente compras em aberto podem ser alteradas.")

    purchase = db.scalar(select(Purchase).where(Purchase.id == purchase_id, Purchase.company_id == user.company_id))
    old_items = list(db.scalars(select(PurchaseItem).where(
        PurchaseItem.company_id == user.company_id, PurchaseItem.purchase_id == purchase_id
    ).order_by(PurchaseItem.id)))
    before_data = _purchase_audit_snapshot(purchase, old_items)
    before_data["status"] = "OPEN"

    supplier = db.scalar(select(Supplier).where(
        Supplier.id == payload.supplier_id, Supplier.company_id == user.company_id, Supplier.active.is_(True)
    ))
    product_ids = {item.product_id for item in payload.items}
    products = list(db.scalars(select(Product).where(
        Product.company_id == user.company_id, Product.id.in_(product_ids), Product.active.is_(True)
    )))
    if supplier is None or {p.id for p in products} != product_ids:
        db.rollback()
        raise HTTPException(status_code=404, detail="Fornecedor ou produto não encontrado nesta empresa.")

    try:
        for item in old_items:
            db.delete(item)
        purchase.supplier_id = supplier.id
        purchase.number = payload.number
        purchase.notes = payload.notes
        for item in payload.items:
            db.add(PurchaseItem(
                company_id=user.company_id, purchase_id=purchase.id, product_id=item.product_id,
                quantity=item.quantity, unit_cost=item.unit_cost
            ))
        purchase.status = "OPEN"
        db.flush()
        new_items = list(db.scalars(select(PurchaseItem).where(
            PurchaseItem.company_id == user.company_id, PurchaseItem.purchase_id == purchase_id
        ).order_by(PurchaseItem.id)))
        db.add(PurchaseAudit(
            company_id=user.company_id, purchase_id=purchase.id, action="UPDATED", actor=user.username,
            before_data=before_data, after_data=_purchase_audit_snapshot(purchase, new_items)
        ))
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Número de compra já cadastrado nesta empresa.")
    db.refresh(purchase)
    return _purchase_payload(purchase, db)


@app.delete("/api/purchases/{purchase_id}", status_code=200)
def cancel_purchase(purchase_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    claim = db.execute(
        update(Purchase)
        .where(Purchase.id == purchase_id, Purchase.company_id == user.company_id, Purchase.status == "OPEN")
        .values(status="CANCELLED")
        .execution_options(synchronize_session=False)
    )
    if claim.rowcount != 1:
        db.rollback()
        exists = db.scalar(select(Purchase.id).where(Purchase.id == purchase_id, Purchase.company_id == user.company_id))
        if exists is None:
            raise HTTPException(status_code=404, detail="Compra não encontrada.")
        raise HTTPException(status_code=409, detail="Somente compras em aberto podem ser canceladas.")
    purchase = db.scalar(select(Purchase).where(Purchase.id == purchase_id, Purchase.company_id == user.company_id))
    items = list(db.scalars(select(PurchaseItem).where(
        PurchaseItem.company_id == user.company_id, PurchaseItem.purchase_id == purchase_id
    ).order_by(PurchaseItem.id)))
    snapshot = _purchase_audit_snapshot(purchase, items)
    snapshot["status"] = "OPEN"
    db.add(PurchaseAudit(
        company_id=user.company_id, purchase_id=purchase.id, action="CANCELLED", actor=user.username,
        before_data=snapshot, after_data={"status": "CANCELLED"}
    ))
    db.commit()
    return {"id": purchase.id, "status": "CANCELLED", "message": "Compra cancelada. O estoque não foi alterado."}


@app.get("/api/purchases/{purchase_id}/audit")
def list_purchase_audit(purchase_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    purchase = db.scalar(select(Purchase).where(
        Purchase.id == purchase_id, Purchase.company_id == user.company_id
    ))
    if purchase is None:
        raise HTTPException(status_code=404, detail="Compra não encontrada.")
    entries = list(db.scalars(select(PurchaseAudit).where(
        PurchaseAudit.company_id == user.company_id, PurchaseAudit.purchase_id == purchase_id
    ).order_by(PurchaseAudit.id)))
    return [{
        "id": entry.id, "action": entry.action, "actor": entry.actor,
        "before_data": entry.before_data, "after_data": entry.after_data,
        "occurred_at": entry.occurred_at
    } for entry in entries]





def _operational_scope(user: User):
    return (
        getattr(user, "operational_branch_id", None),
        getattr(user, "operational_pos_id", None),
    )


def _cash_register_scope(user: User):
    branch_id, pos_id = _operational_scope(user)
    filters = [CashRegister.company_id == user.company_id]
    if branch_id is None or pos_id is None:
        filters.extend([CashRegister.branch_id.is_(None), CashRegister.pos_id.is_(None)])
    else:
        filters.extend([CashRegister.branch_id == branch_id, CashRegister.pos_id == pos_id])
    return filters


def _sales_visibility_scope(user: User, db: Session):
    if user.role == "owner":
        return []
    if user.role == "operator":
        _, pos_id = _operational_scope(user)
        return [Sale.pos_id.is_(None)] if pos_id is None else [Sale.pos_id == pos_id]
    if user.role == "admin":
        branch_id, _ = _operational_scope(user)
        if branch_id is None:
            return []
        branch_ids = list(db.scalars(select(UserBranchAccess.branch_id).where(
            UserBranchAccess.company_id == user.company_id,
            UserBranchAccess.user_id == user.id,
            UserBranchAccess.revoked_at.is_(None),
        )))
        return [Sale.branch_id.in_(branch_ids)] if branch_ids else [Sale.id == -1]
    _, pos_id = _operational_scope(user)
    return [Sale.pos_id.is_(None)] if pos_id is None else [Sale.pos_id == pos_id]


def _cash_register_or_404(register_id: int, user: User, db: Session, require_open: bool = True):
    register = db.scalar(select(CashRegister).where(
        CashRegister.id == register_id,
        *_cash_register_scope(user)
    ))
    if register is None:
        raise HTTPException(status_code=404, detail="Caixa não encontrado.")
    if require_open and register.status != "OPEN":
        raise HTTPException(status_code=409, detail="Caixa fechado.")
    return register


def _sale_payload(sale: Sale, db: Session):
    items = list(db.scalars(select(SaleItem).where(
        SaleItem.company_id == sale.company_id, SaleItem.sale_id == sale.id
    ).order_by(SaleItem.id)))
    payments = list(db.scalars(select(SalePayment).where(
        SalePayment.company_id == sale.company_id, SalePayment.sale_id == sale.id
    ).order_by(SalePayment.id)))
    return {
        "id": sale.id, "status": sale.status, "operator": sale.operator,
        "branch_id": sale.branch_id, "pos_id": sale.pos_id,
        "subtotal": str(sale.subtotal), "discount_total": str(sale.discount_total),
        "total": str(sale.total), "discount_authorizer": sale.discount_authorizer,
        "created_at": sale.created_at,
        "items": [{"product_id": x.product_id, "sku": x.sku, "description": x.description,
                   "quantity": str(x.quantity), "unit_price": str(x.unit_price),
                   "discount": str(x.discount), "line_total": str(x.line_total)} for x in items],
        "payments": [{"method": x.method, "amount": str(x.amount), "machine": x.machine} for x in payments],
    }


@app.post("/api/cash-registers", status_code=201)
def open_cash_register(payload: CashRegisterOpen, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    opened = db.scalar(select(CashRegister.id).where(
        *_cash_register_scope(user), CashRegister.status == "OPEN"
    ))
    if opened is not None:
        raise HTTPException(status_code=409, detail="Já existe um caixa aberto neste PDV.")
    branch_id, pos_id = _operational_scope(user)
    register = CashRegister(
        company_id=user.company_id, branch_id=branch_id, pos_id=pos_id,
        opening_float=payload.opening_float, opened_by=user.username, status="OPEN"
    )
    db.add(register)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Já existe um caixa aberto neste PDV.")
    db.refresh(register)
    return {"id": register.id, "status": register.status, "opening_float": str(register.opening_float),
            "branch_id": register.branch_id, "pos_id": register.pos_id,
            "opened_by": register.opened_by, "opened_at": register.opened_at}


@app.get("/api/cash-registers/current")
def current_cash_register(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    register = db.scalar(select(CashRegister).where(
        *_cash_register_scope(user), CashRegister.status == "OPEN"
    ).order_by(CashRegister.id.desc()))
    if register is None:
        return {"status": "CLOSED"}
    return {"id": register.id, "status": register.status, "opening_float": str(register.opening_float),
            "branch_id": register.branch_id, "pos_id": register.pos_id,
            "opened_by": register.opened_by, "opened_at": register.opened_at}


@app.post("/api/cash-registers/{register_id}/movements", status_code=201)
def create_cash_movement(register_id: int, payload: CashMovementCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    register = _cash_register_or_404(register_id, user, db)
    movement = CashMovement(
        company_id=user.company_id, register_id=register.id, movement_type=payload.movement_type,
        amount=payload.amount, notes=payload.notes, actor=user.username
    )
    db.add(movement)
    db.commit()
    db.refresh(movement)
    return {"id": movement.id, "movement_type": movement.movement_type, "amount": str(movement.amount),
            "actor": movement.actor, "branch_id": register.branch_id, "pos_id": register.pos_id,
        "occurred_at": movement.occurred_at}


@app.post("/api/cash-registers/{register_id}/close")
def close_cash_register(register_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    claim = db.execute(update(CashRegister).where(
        CashRegister.id == register_id, CashRegister.company_id == user.company_id,
        CashRegister.status == "OPEN",
        *_cash_register_scope(user)
    ).values(status="CLOSING").execution_options(synchronize_session=False))
    if claim.rowcount != 1:
        db.rollback()
        raise HTTPException(status_code=409, detail="Caixa já fechado ou em processo de fechamento.")
    register = db.scalar(select(CashRegister).where(
        CashRegister.id == register_id, *_cash_register_scope(user)
    ))
    sales = list(db.scalars(select(Sale).where(
        Sale.company_id == user.company_id, Sale.register_id == register.id, Sale.status == "COMPLETED"
    )))
    sale_ids = [sale.id for sale in sales]
    payment_totals = {"DINHEIRO": Decimal("0.00"), "PIX": Decimal("0.00"), "CARTAO": Decimal("0.00")}
    if sale_ids:
        payments = db.scalars(select(SalePayment).where(
            SalePayment.company_id == user.company_id, SalePayment.sale_id.in_(sale_ids)
        ))
        for payment in payments:
            if payment.method in payment_totals:
                payment_totals[payment.method] += payment.amount
    cash_paid = payment_totals["DINHEIRO"].quantize(Decimal("0.01"))
    pix_paid = payment_totals["PIX"].quantize(Decimal("0.01"))
    card_paid = payment_totals["CARTAO"].quantize(Decimal("0.01"))
    movements = list(db.scalars(select(CashMovement).where(
        CashMovement.company_id == user.company_id, CashMovement.register_id == register.id
    )))
    supplies = sum((m.amount for m in movements if m.movement_type == "SUPRIMENTO"), Decimal("0.00"))
    withdrawals = sum((m.amount for m in movements if m.movement_type == "SANGRIA"), Decimal("0.00"))
    expected = (register.opening_float + cash_paid + supplies - withdrawals).quantize(Decimal("0.01"))
    register.status = "CLOSED"
    register.closed_by = user.username
    register.closed_at = datetime.now(timezone.utc)
    db.commit()
    return {"id": register.id, "status": "CLOSED", "expected_cash": str(expected),
            "cash_sales": str(cash_paid), "pix_sales": str(pix_paid), "card_sales": str(card_paid),
            "supplies": str(supplies), "withdrawals": str(withdrawals),
            "closed_by": user.username, "closed_at": register.closed_at}


@app.post("/api/sales", status_code=201)
def create_sale(payload: SaleCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    branch_id, pos_id = _operational_scope(user)
    existing = db.scalar(select(Sale).where(
        Sale.company_id == user.company_id, Sale.idempotency_key == payload.idempotency_key
    ))
    if existing is not None:
        if existing.branch_id != branch_id or existing.pos_id != pos_id:
            raise HTTPException(status_code=409, detail="Chave de venda já vinculada a outro PDV.")
        return _sale_payload(existing, db)

    register_claim = db.execute(update(CashRegister).where(
        *_cash_register_scope(user), CashRegister.status == "OPEN"
    ).values(id=CashRegister.id).execution_options(synchronize_session=False))
    if register_claim.rowcount < 1:
        db.rollback()
        raise HTTPException(status_code=409, detail="Abra o caixa antes de registrar vendas.")
    register = db.scalar(select(CashRegister).where(
        *_cash_register_scope(user), CashRegister.status == "OPEN"
    ).order_by(CashRegister.id.desc()))
    if register is None:
        db.rollback()
        raise HTTPException(status_code=409, detail="Caixa indisponível.")

    product_ids = sorted({item.product_id for item in payload.items})
    products = {}
    for product_id in product_ids:
        claim = db.execute(
            update(Product).where(
                Product.id == product_id, Product.company_id == user.company_id, Product.active.is_(True)
            ).values(id=Product.id).execution_options(synchronize_session=False)
        )
        if claim.rowcount != 1:
            db.rollback()
            raise HTTPException(status_code=404, detail=f"Produto {product_id} não encontrado.")
        product = db.scalar(select(Product).where(
            Product.id == product_id, Product.company_id == user.company_id, Product.active.is_(True)
        ))
        products[product_id] = product

    subtotal = Decimal("0.00")
    discount_total = Decimal("0.00")
    calculated_items = []
    for item in payload.items:
        product = products[item.product_id]
        unit_price = Decimal(product.sale_price).quantize(Decimal("0.01"))
        gross = (item.quantity * unit_price).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if item.discount > gross:
            db.rollback()
            raise HTTPException(status_code=422, detail="Desconto maior que o valor do item.")
        line_total = gross - item.discount
        subtotal += gross
        discount_total += item.discount
        calculated_items.append((item, product, unit_price, line_total))

    total = subtotal - discount_total
    if total <= 0:
        db.rollback()
        raise HTTPException(status_code=422, detail="O total da venda deve ser maior que zero.")
    paid = sum((p.amount for p in payload.payments), Decimal("0.00"))
    if paid != total:
        db.rollback()
        raise HTTPException(status_code=422, detail="A soma dos pagamentos deve ser igual ao total da venda.")

    discount_pct = (discount_total / subtotal * Decimal("100")) if subtotal else Decimal("0")
    authorizer = None
    if discount_pct > Decimal(user.discount_limit_pct):
        if not payload.discount_authorizer_username or not payload.discount_authorizer_password:
            db.rollback()
            raise HTTPException(status_code=403, detail="Desconto acima do limite. Autorização de responsável necessária.")
        approver = db.scalar(select(User).where(
            User.company_id == user.company_id,
            User.username == payload.discount_authorizer_username,
            User.active.is_(True),
            User.role.in_(["admin", "owner"])
        ))
        if approver is None or not verify_password(payload.discount_authorizer_password, approver.password_hash):
            db.rollback()
            raise HTTPException(status_code=403, detail="Autorização de desconto inválida.")
        authorizer = approver.username

    for item, product, unit_price, line_total in calculated_items:
        movements = list(db.scalars(select(InventoryMovement).where(
            InventoryMovement.company_id == user.company_id,
            InventoryMovement.product_id == product.id
        )))
        stock = sum((m.quantity if m.direction == "IN" else -m.quantity for m in movements), Decimal("0"))
        already_reserved = sum((x[0].quantity for x in calculated_items if x[0].product_id == product.id), Decimal("0"))
        if already_reserved > stock:
            db.rollback()
            raise HTTPException(status_code=409, detail=f"Estoque insuficiente para {product.sku}.")

    sale = Sale(
        company_id=user.company_id, branch_id=branch_id, pos_id=pos_id,
        register_id=register.id, idempotency_key=payload.idempotency_key,
        operator=user.username, subtotal=subtotal, discount_total=discount_total,
        total=total, discount_authorizer=authorizer, status="COMPLETED"
    )
    db.add(sale)
    try:
        db.flush()
        for item, product, unit_price, line_total in calculated_items:
            db.add(SaleItem(
                company_id=user.company_id, sale_id=sale.id, product_id=product.id,
                sku=product.sku, description=product.description, quantity=item.quantity,
                unit_price=unit_price, discount=item.discount, line_total=line_total
            ))
            db.add(InventoryMovement(
                company_id=user.company_id, branch_id=branch_id, pos_id=pos_id,
                product_id=product.id, direction="OUT",
                quantity=item.quantity, reference=f"VENDA:{sale.id}",
                notes="Baixa automática por venda", created_by=user.username
            ))
        for payment in payload.payments:
            db.add(SalePayment(
                company_id=user.company_id, sale_id=sale.id, method=payment.method,
                amount=payment.amount, machine=payment.machine
            ))
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = db.scalar(select(Sale).where(
            Sale.company_id == user.company_id, Sale.idempotency_key == payload.idempotency_key
        ))
        if existing is not None:
            if existing.branch_id != branch_id or existing.pos_id != pos_id:
                raise HTTPException(status_code=409, detail="Chave de venda já vinculada a outro PDV.")
            return _sale_payload(existing, db)
        raise HTTPException(status_code=409, detail="Conflito ao registrar venda. Tente consultar o histórico.")
    db.refresh(sale)
    return _sale_payload(sale, db)


@app.get("/api/sales")
def list_sales(
    date_from: date | None = None,
    date_to: date | None = None,
    limit: int = 100,
    offset: int = 0,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if limit < 1 or limit > 200 or offset < 0:
        raise HTTPException(status_code=422, detail="Paginação inválida.")
    if date_from and date_to and date_from > date_to:
        raise HTTPException(status_code=422, detail="A data inicial deve ser anterior ou igual à data final.")

    # Os filtros representam dias do calendário brasileiro, convertidos para UTC
    # antes da consulta ao banco.
    local_tz = timezone(timedelta(hours=-3))
    filters = [Sale.company_id == user.company_id, *_sales_visibility_scope(user, db)]
    if date_from:
        start_local = datetime.combine(date_from, time.min, tzinfo=local_tz)
        filters.append(Sale.created_at >= start_local.astimezone(timezone.utc))
    if date_to:
        end_local = datetime.combine(date_to + timedelta(days=1), time.min, tzinfo=local_tz)
        filters.append(Sale.created_at < end_local.astimezone(timezone.utc))

    sales = list(db.scalars(
        select(Sale).where(*filters).order_by(Sale.created_at.desc(), Sale.id.desc())
        .offset(offset).limit(limit)
    ))
    return [_sale_payload(sale, db) for sale in sales]


@app.get("/api/reports/sales")
def sales_management_report(
    date_from: date | None = None,
    date_to: date | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if date_from and date_to and date_from > date_to:
        raise HTTPException(status_code=422, detail="A data inicial deve ser anterior ou igual à data final.")

    local_tz = timezone(timedelta(hours=-3))
    filters = [Sale.company_id == user.company_id, Sale.status == "COMPLETED", *_sales_visibility_scope(user, db)]
    if date_from:
        start_local = datetime.combine(date_from, time.min, tzinfo=local_tz)
        filters.append(Sale.created_at >= start_local.astimezone(timezone.utc))
    if date_to:
        end_local = datetime.combine(date_to + timedelta(days=1), time.min, tzinfo=local_tz)
        filters.append(Sale.created_at < end_local.astimezone(timezone.utc))

    sales = list(db.scalars(select(Sale).where(*filters).order_by(Sale.created_at, Sale.id)))
    sale_ids = [sale.id for sale in sales]
    payments = list(db.scalars(select(SalePayment).where(
        SalePayment.company_id == user.company_id,
        SalePayment.sale_id.in_(sale_ids)
    ).order_by(SalePayment.id))) if sale_ids else []

    payment_totals = {}
    operator_totals = {}
    for payment in payments:
        key = (payment.method, payment.machine or "")
        bucket = payment_totals.setdefault(key, Decimal("0.00"))
        payment_totals[key] = bucket + Decimal(payment.amount)

    for sale in sales:
        bucket = operator_totals.setdefault(sale.operator, {
            "sales_count": 0, "subtotal": Decimal("0.00"),
            "discount_total": Decimal("0.00"), "total": Decimal("0.00")
        })
        bucket["sales_count"] += 1
        bucket["subtotal"] += Decimal(sale.subtotal)
        bucket["discount_total"] += Decimal(sale.discount_total)
        bucket["total"] += Decimal(sale.total)

    subtotal = sum((Decimal(sale.subtotal) for sale in sales), Decimal("0.00"))
    discounts = sum((Decimal(sale.discount_total) for sale in sales), Decimal("0.00"))
    total = sum((Decimal(sale.total) for sale in sales), Decimal("0.00"))
    count = len(sales)

    return {
        "date_from": date_from.isoformat() if date_from else None,
        "date_to": date_to.isoformat() if date_to else None,
        "sales_count": count,
        "subtotal": str(subtotal),
        "discount_total": str(discounts),
        "total": str(total),
        "average_ticket": str((total / count).quantize(Decimal("0.01")) if count else Decimal("0.00")),
        "payments": [
            {"method": method, "machine": machine or None, "total": str(amount)}
            for (method, machine), amount in sorted(payment_totals.items())
        ],
        "operators": [
            {"operator": operator, "sales_count": values["sales_count"],
             "subtotal": str(values["subtotal"]), "discount_total": str(values["discount_total"]),
             "total": str(values["total"])}
            for operator, values in sorted(operator_totals.items())
        ],
    }


# Interface web da versão de homologação, servida pela mesma origem da API.
_FRONTEND_DIR = Path(__file__).resolve().parents[2] / "frontend"
if _FRONTEND_DIR.is_dir():
    app.mount("/", StaticFiles(directory=str(_FRONTEND_DIR), html=True), name="frontend")
