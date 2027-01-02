import re
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, field_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from .transport import transport_router
from .common import database, operator
from .models import Base, Driver, Vehicle


class VehicleIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    plate: str
    vin: str

    @field_validator("plate")
    @classmethod
    def check_plate(cls, value):
        value = value.replace(" ", "")
        if not re.fullmatch(r"[a-zA-Z0-9]{3,12}", value):
            raise ValueError("Rejestracja musi mieć od 3 do 12 liter lub cyfr.")
        return value.upper()

    @field_validator("vin")
    @classmethod
    def check_vin(cls, value):
        if not re.fullmatch(r"[A-HJ-NPR-Za-hj-npr-z0-9]{17}", value):
            raise ValueError("VIN musi mieć 17 znaków. Litery I, O i Q są niedozwolone.")
        return value.upper()


class DriverIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    employee_no: str
    name: str

    @field_validator("employee_no")
    @classmethod
    def check_number(cls, value):
        if len(value) > 20 or not re.fullmatch(r"[A-Za-z0-9]+(-[A-Za-z0-9]+)*", value):
            raise ValueError("Podaj do 20 znaków, np. K-123. Myślnik może rozdzielać grupy liter i cyfr.")
        return value.upper()

    @field_validator("name")
    @classmethod
    def check_name(cls, value):
        value = " ".join(value.split())
        parts = re.split("[ ’'-]", value)
        if not 2 <= len(value) <= 90 or not all(p.isalpha() for p in parts):
            raise ValueError("Podaj imię i nazwisko bez cyfr. Możesz użyć myślnika lub apostrofu.")
        return value


def save(db, item):
    plate = item.plate if isinstance(item, Vehicle) else None
    current_id = item.id
    db.add(item)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        if isinstance(item, Driver):
            message = "Kierowca z takim numerem pracownika już istnieje."
        elif db.scalar(select(Vehicle.id).where(Vehicle.plate == plate, Vehicle.id != current_id)):
            message = "Numer rejestracyjny jest już zajęty."
        else:
            message = "Pojazd z takim VIN już istnieje."
        raise HTTPException(409, message) from None
    return item


def create_app(path="fleet.db"):
    app = FastAPI(title="Fleet Service", dependencies=[Depends(operator)])
    session = database(path, Base)
    customer_db = Path(path).with_name("transport.db")
    app.include_router(transport_router(customer_db, session))

    @app.exception_handler(RequestValidationError)
    async def invalid_form(request, exc):
        messages = []
        for err in exc.errors():
            reason = err.get("ctx", {}).get("error")
            messages.append(str(reason) if reason else "Uzupełnij wymagane pola.")
        return JSONResponse(status_code=422, content={"detail": " ".join(dict.fromkeys(messages))})

    @app.get("/", include_in_schema=False)
    def home():
        return FileResponse(Path(__file__).with_name("fleet.html"))

    @app.post("/vehicles", status_code=201)
    def create_vehicle(data: VehicleIn, db=Depends(session)):
        return save(db, Vehicle(**data.model_dump()))

    @app.put("/vehicles/{vehicle_id}")
    def update_vehicle(vehicle_id: int, data: VehicleIn, db=Depends(session)):
        vehicle = db.get(Vehicle, vehicle_id)
        if vehicle is None:
            raise HTTPException(404, "Nie znaleziono pojazdu.")
        for field, value in data.model_dump().items():
            setattr(vehicle, field, value)
        return save(db, vehicle)

    @app.get("/vehicles")
    def vehicles(db=Depends(session)):
        return db.scalars(select(Vehicle).order_by(Vehicle.id)).all()

    @app.post("/drivers", status_code=201)
    def create_driver(data: DriverIn, db=Depends(session)):
        return save(db, Driver(**data.model_dump()))

    @app.put("/drivers/{driver_id}")
    def update_driver(driver_id: int, data: DriverIn, db=Depends(session)):
        driver = db.get(Driver, driver_id)
        if driver is None:
            raise HTTPException(404, "Nie znaleziono kierowcy.")
        for field, value in data.model_dump().items():
            setattr(driver, field, value)
        return save(db, driver)

    @app.get("/drivers")
    def drivers(db=Depends(session)):
        return db.scalars(select(Driver).order_by(Driver.id)).all()

    return app


app = create_app()
