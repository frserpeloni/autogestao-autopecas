import os

from fastapi import Depends, FastAPI, Header, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.database import Base, engine, get_db
from backend.app.models import Product
from backend.app.schemas import ProductCreate, ProductRead

app = FastAPI(title="SERMAX AUTOGESTÃO API", version="0.1.0")


@app.on_event("startup")
def create_development_tables():
    if os.getenv("AUTOGESTAO_AUTO_CREATE_SCHEMA", "true").lower() == "true":
        Base.metadata.create_all(bind=engine)


def get_company_id(x_company_id: str = Header(..., min_length=1, max_length=64)) -> str:
    # Identificador de escopo para desenvolvimento. Autenticação real será implementada
    # antes de qualquer uso com dados comerciais ou exposição em rede.
    return x_company_id.strip()


@app.get("/health")
def health():
    return {"status": "ok", "service": "autogestao-api"}


@app.post("/api/products", response_model=ProductRead, status_code=201)
def create_product(
    payload: ProductCreate,
    company_id: str = Depends(get_company_id),
    db: Session = Depends(get_db),
):
    product = Product(company_id=company_id, **payload.model_dump())
    db.add(product)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="SKU já cadastrado nesta empresa.")
    db.refresh(product)
    return product


@app.get("/api/products", response_model=list[ProductRead])
def list_products(
    company_id: str = Depends(get_company_id),
    db: Session = Depends(get_db),
):
    statement = select(Product).where(Product.company_id == company_id).order_by(Product.id)
    return list(db.scalars(statement))


@app.get("/api/products/{product_id}", response_model=ProductRead)
def get_product(
    product_id: int,
    company_id: str = Depends(get_company_id),
    db: Session = Depends(get_db),
):
    statement = select(Product).where(
        Product.id == product_id, Product.company_id == company_id
    )
    product = db.scalar(statement)
    if product is None:
        raise HTTPException(status_code=404, detail="Produto não encontrado.")
    return product
