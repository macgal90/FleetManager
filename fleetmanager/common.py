import os
import secrets
from typing import Annotated

from fastapi import Depends, HTTPException
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session


def operator(user: Annotated[HTTPBasicCredentials, Depends(HTTPBasic())]):
    password = os.getenv("FM_ADMIN_PASSWORD", "")
    if not password:
        raise HTTPException(503, "Ustaw FM_ADMIN_PASSWORD przed uruchomieniem.")
    if user.username != "operator" or not secrets.compare_digest(
        user.password.encode(), password.encode()
    ):
        raise HTTPException(401, "Odmowa dostępu", headers={"WWW-Authenticate": "Basic"})


def database(name, base):
    engine = create_engine("sqlite:///" + str(name), connect_args={"timeout": 10})

    @event.listens_for(engine, "connect")
    def configure(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")

    base.metadata.create_all(engine)

    def session():
        with Session(engine, expire_on_commit=False) as db:
            yield db

    return session
