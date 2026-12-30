import re

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, field_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from .common import database


class Base(DeclarativeBase):
    pass


class Customer(Base):
    __tablename__ = "customers"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    nip: Mapped[str] = mapped_column(unique=True)


class CustomerIn(BaseModel):
    name: str
    nip: str

    @field_validator("name")
    @classmethod
    def check_name(cls, value):
        name = " ".join(value.split())
        if not 2 <= len(name) <= 120 or not any(c.isalnum() for c in name):
            raise ValueError("Podaj nazwę firmy o długości od 2 do 120 znaków.")
        return name

    @field_validator("nip")
    @classmethod
    def check_nip(cls, value):
        nip = value.replace("-", "").replace(" ", "")
        if not re.fullmatch(r"[0-9]{10}", nip):
            raise ValueError("NIP musi zawierać 10 cyfr.")
        weights = (6, 5, 7, 2, 3, 4, 5, 6, 7)
        checksum = sum(int(n) * w for n, w in zip(nip, weights)) % 11
        if checksum != int(nip[-1]) or nip == "0000000000":
            raise ValueError("Nieprawidłowa suma kontrolna lub pusty NIP.")
        return nip


def customers_router(path):
    router = APIRouter(prefix="/customers", tags=["Klienci"])
    session = database(path, Base)

    def save(db, customer, data):
        customer.name = data.name
        customer.nip = data.nip
        db.add(customer)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, "Firma o takim NIP już istnieje.") from None
        return customer

    @router.get("")
    def customers(db=Depends(session)):
        return db.scalars(select(Customer).order_by(Customer.id)).all()

    @router.post("", status_code=201)
    def create_customer(data: CustomerIn, db=Depends(session)):
        return save(db, Customer(), data)

    @router.put("/{customer_id}")
    def edit_customer(customer_id: int, data: CustomerIn, db=Depends(session)):
        row = db.get(Customer, customer_id)
        if row is None:
            raise HTTPException(404, "Nie znaleziono klienta.")
        return save(db, row, data)

    return router
