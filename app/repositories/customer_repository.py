from sqlalchemy.orm import Session

from app.models.customer import Customer


def create_customer(
    db: Session,
    *,
    full_name: str,
    document_number: str,
    wallet_address: str | None = None,
) -> Customer:
    customer = Customer(
        full_name=full_name,
        document_number=document_number,
        wallet_address=wallet_address,
    )
    db.add(customer)
    db.flush()
    return customer


def get_customer_by_id(db: Session, customer_id: str) -> Customer | None:
    return db.get(Customer, customer_id)


def get_customer_by_document(db: Session, document_number: str) -> Customer | None:
    return db.query(Customer).filter(Customer.document_number == document_number).first()