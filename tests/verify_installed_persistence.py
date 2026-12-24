"""Verify installed Windows app data survives a full process restart."""
from decimal import Decimal
from sqlalchemy import select
from backend.app.database import SessionLocal
from backend.app.models import CashRegister, Company, Product, Sale, SalePayment, User


def main():
    with SessionLocal() as db:
        company = db.get(Company, "tiger")
        assert company is not None and company.active, "Empresa de teste não persistiu."
        admin = db.scalar(select(User).where(User.company_id == "tiger", User.username == "admin"))
        assert admin is not None and admin.active, "Administrador de teste não persistiu."
        product = db.scalar(select(Product).where(Product.company_id == "tiger", Product.sku == "E2E-PROD-001"))
        assert product is not None, "Produto cadastrado não persistiu após reiniciar o aplicativo."
        assert product.description == "Produto E2E", "Descrição do produto diverge após reiniciar."
        sale = db.scalar(select(Sale).where(Sale.company_id == "tiger", Sale.id == 1))
        assert sale is not None and sale.status == "COMPLETED", "Venda não persistiu como concluída."
        assert Decimal(sale.total) == Decimal("20.00"), "Total da venda persistido está incorreto."
        payments = list(db.scalars(select(SalePayment).where(
            SalePayment.company_id == "tiger", SalePayment.sale_id == sale.id
        ).order_by(SalePayment.id)))
        assert len(payments) == 2, f"Esperados 2 pagamentos, encontrados {len(payments)}."
        assert sum((Decimal(item.amount) for item in payments), Decimal("0.00")) == Decimal("20.00"), "Soma dos pagamentos diverge do total da venda."
        assert {item.method for item in payments} == {"DINHEIRO", "CARTAO"}, "Formas de pagamento não persistiram corretamente."
        register = db.get(CashRegister, sale.register_id)
        assert register is not None and register.status == "CLOSED", "Caixa fechado não persistiu após reiniciar."
        assert register.closed_at is not None and register.closed_by == "admin", "Dados do fechamento do caixa não persistiram."
        result = {
            "company": company.id,
            "admin": admin.username,
            "product_sku": product.sku,
            "sale_id": sale.id,
            "sale_total": str(sale.total),
            "payment_count": len(payments),
            "payment_methods": sorted(item.method for item in payments),
            "cash_register_id": register.id,
            "cash_register_status": register.status,
            "closed_by": register.closed_by,
        }
        print("PERSISTENCE_VERIFICATION=PASS")
        print(result)


if __name__ == "__main__":
    main()
