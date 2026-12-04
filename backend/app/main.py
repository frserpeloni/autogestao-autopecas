import os
from pathlib import Path
from decimal import Decimal
from fastapi import Depends, FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from backend.app.database import Base, engine, get_db
from backend.app.models import InventoryMovement, Product, Purchase, PurchaseAudit, PurchaseItem, Supplier, User, VehicleApplication
from backend.app.schemas import InventoryMovementCreate, InventoryMovementRead, LoginRequest, ProductCreate, ProductRead, ProductStockRead, PurchaseCreate, PurchaseRead, PurchaseUpdate, SupplierCreate, SupplierRead, TokenRead, VehicleApplicationCreate, VehicleApplicationRead
from backend.app.security import get_current_user, issue_token, verify_password

app = FastAPI(title="SERMAX AUTOGESTÃO API", version="0.3.0")

@app.on_event("startup")
def create_development_tables():
    if os.getenv("AUTOGESTAO_AUTO_CREATE_SCHEMA", "true").lower() == "true":
        Base.metadata.create_all(bind=engine)

@app.get("/health")
def health():
    return {"status": "ok", "service": "autogestao-api"}

@app.post("/api/auth/login", response_model=TokenRead)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.company_id == payload.company_id, User.username == payload.username, User.active.is_(True)))
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Usuário ou senha inválidos.")
    return TokenRead(access_token=issue_token(user), expires_in=3600)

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


# Interface web da versão de homologação, servida pela mesma origem da API.
_FRONTEND_DIR = Path(__file__).resolve().parents[2] / "frontend"
if _FRONTEND_DIR.is_dir():
    app.mount("/", StaticFiles(directory=str(_FRONTEND_DIR), html=True), name="frontend")
