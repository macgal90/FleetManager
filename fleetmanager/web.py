from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from .common import database, operator
from .models import Base, Driver, Vehicle


class VehicleIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, str_to_upper=True)
    plate: str = Field(pattern=r"^[a-zA-Z0-9]{3,12}$")
    vin: str = Field(pattern=r"^[a-hj-npr-zA-HJ-NPR-Z0-9]{17}$")


class DriverIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    employee_no: str = Field(pattern=r"^[A-Za-z0-9-]{1,20}$")
    name: str = Field(min_length=2, max_length=90)


def save(db, item):
    db.add(item)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Taki identyfikator już istnieje.") from None
    return item


def create_app(path="fleet.db"):
    app = FastAPI(title="Fleet Service", dependencies=[Depends(operator)])
    session = database(path, Base)

    @app.get("/", include_in_schema=False)
    def home():
        return FileResponse(Path(__file__).with_name("fleet.html"))

    @app.post("/vehicles", status_code=201)
    def create_vehicle(data: VehicleIn, db=Depends(session)):
        values = data.model_dump()
        return save(db, Vehicle(**{k: v.upper() for k, v in values.items()}))

    @app.get("/vehicles")
    def vehicles(db=Depends(session)):
        return db.scalars(select(Vehicle).order_by(Vehicle.id)).all()

    @app.post("/drivers", status_code=201)
    def create_driver(data: DriverIn, db=Depends(session)):
        return save(db, Driver(employee_no=data.employee_no.upper(), name=data.name))

    @app.get("/drivers")
    def drivers(db=Depends(session)):
        return db.scalars(select(Driver).order_by(Driver.id)).all()

    return app


app = create_app()
