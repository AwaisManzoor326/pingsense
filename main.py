import os
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, HttpUrl
from pydantic import Field as InputField
from sqlmodel import Field, Session, SQLModel, create_engine, select

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///pingsense.db")
connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args)


def now():
    return datetime.now(timezone.utc)


class Monitor(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    name: str
    url: str


# A separate table, so an existing database keeps working
class MonitorLimit(SQLModel, table=True):
    monitor_id: int = Field(foreign_key="monitor.id", primary_key=True)
    until: datetime


class Check(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    monitor_id: int = Field(foreign_key="monitor.id", index=True)
    status_code: int | None = None
    response_ms: float | None = None
    error: str | None = None
    checked_at: datetime = Field(default_factory=now)


class Incident(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    monitor_id: int = Field(foreign_key="monitor.id", index=True)
    started_at: datetime = Field(default_factory=now)
    resolved_at: datetime | None = None
    ai_report: str | None = None


class MonitorCreate(BaseModel):
    name: str
    url: HttpUrl
    duration_minutes: int | None = InputField(default=None, ge=1, le=43200)


@asynccontextmanager
async def lifespan(app):
    SQLModel.metadata.create_all(engine)
    yield


app = FastAPI(title="PingSense", lifespan=lifespan)


@app.post("/monitors", status_code=201)
def add_monitor(data: MonitorCreate):
    with Session(engine) as session:
        monitor = Monitor(name=data.name, url=str(data.url))
        session.add(monitor)
        session.flush()
        if data.duration_minutes:
            until = now() + timedelta(minutes=data.duration_minutes)
            session.add(MonitorLimit(monitor_id=monitor.id, until=until))
        session.commit()
        session.refresh(monitor)
        return monitor


@app.get("/monitors")
def list_monitors():
    with Session(engine) as session:
        limits = {x.monitor_id: x.until for x in session.exec(select(MonitorLimit))}
        return [
            {**m.model_dump(), "until": limits.get(m.id)}
            for m in session.exec(select(Monitor))
        ]


@app.delete("/monitors/{monitor_id}", status_code=204)
def delete_monitor(monitor_id: int):
    with Session(engine) as session:
        monitor = session.get(Monitor, monitor_id)
        if not monitor:
            raise HTTPException(404, "Monitor not found")
        for table in (Check, Incident, MonitorLimit):
            for row in session.exec(select(table).where(table.monitor_id == monitor_id)):
                session.delete(row)
        session.flush()  # child rows must go first
        session.delete(monitor)
        session.commit()


@app.get("/monitors/{monitor_id}/checks")
def list_checks(monitor_id: int):
    with Session(engine) as session:
        if not session.get(Monitor, monitor_id):
            raise HTTPException(404, "Monitor not found")
        query = (
            select(Check)
            .where(Check.monitor_id == monitor_id)
            .order_by(Check.id.desc())
            .limit(50)
        )
        return session.exec(query).all()


@app.get("/incidents")
def list_incidents():
    with Session(engine) as session:
        return session.exec(select(Incident)).all()