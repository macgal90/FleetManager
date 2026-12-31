import re
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import CheckConstraint, ForeignKey, select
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


class Order(Base):
    __tablename__ = "orders"
    __table_args__ = (CheckConstraint("delivery_on >= pickup_on"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"), index=True)
    origin: Mapped[str]
    destination: Mapped[str]
    service_type: Mapped[str]
    pickup_on: Mapped[date]
    delivery_on: Mapped[date]
    status: Mapped[str] = mapped_column(default="nowe")


class OrderIn(BaseModel):
    customer_id: int = Field(gt=0, le=9223372036854775807)
    origin: str
    destination: str
    service_type: str
    pickup_on: date
    delivery_on: date

    @field_validator("origin", "destination", "service_type")
    @classmethod
    def check_text(cls, value):
        value = " ".join(value.split())
        if not 2 <= len(value) <= 120:
            raise ValueError("Miejsca odbioru, dostawy i rodzaj przewozu muszą mieć od 2 do 120 znaków.")
        return value


def transport_router(path):
    router = APIRouter()
    clients = APIRouter(prefix="/customers", tags=["Klienci"])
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

    @clients.get("")
    def customers(db=Depends(session)):
        return db.scalars(select(Customer).order_by(Customer.id)).all()

    @clients.post("", status_code=201)
    def create_customer(data: CustomerIn, db=Depends(session)):
        return save(db, Customer(), data)

    @clients.put("/{customer_id}")
    def edit_customer(customer_id: int, data: CustomerIn, db=Depends(session)):
        row = db.get(Customer, customer_id)
        if row is None:
            raise HTTPException(404, "Nie znaleziono klienta.")
        return save(db, row, data)

    router.include_router(clients)

    @router.get("/orders", tags=["Zlecenia"])
    def orders(customer_id: int | None = Query(None, gt=0, le=9223372036854775807), db=Depends(session)):
        query = select(Order).order_by(Order.id.desc())
        if customer_id is not None:
            query = query.where(Order.customer_id == customer_id)
        return db.scalars(query).all()

    @router.post("/orders", status_code=201, tags=["Zlecenia"])
    def create_order(data: OrderIn, db=Depends(session)):
        if data.delivery_on < data.pickup_on:
            raise HTTPException(422, "Dostawa nie może poprzedzać odbioru.")
        if db.get(Customer, data.customer_id) is None:
            raise HTTPException(404, "Nie znaleziono klienta.")
        order = Order(**data.model_dump())
        db.add(order)
        db.commit()
        return order

    return router
